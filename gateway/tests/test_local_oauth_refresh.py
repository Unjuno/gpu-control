"""Refresh rotation, grant continuity, and revocation contracts."""

from contextlib import contextmanager
import secrets
import threading
import time
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from gpu_gateway.app import create_app
from gpu_gateway.auth import Auth
from gpu_gateway.config import Settings
from gpu_gateway.workload_config import Workload
from gpu_gateway.local_oauth import LocalOAuth, oauth_clients, oauth_codes, oauth_tokens
from gpu_gateway.local_owner_auth import LocalOwnerAuth
from gpu_gateway.service import ExperimentService, GatewayError
from gpu_gateway.store import Store
from gpu_gateway.oauth_pkce import s256_code_challenge as challenge


def test_refresh_rotation_and_grant_revocation_are_atomic(tmp_path, monkeypatch):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'oauth-revoke-race.db'}",
        public_url="https://gateway.example",
    )
    store = Store(settings.database_url)
    store.initialize()
    oauth = LocalOAuth(settings, store, LocalOwnerAuth(store))
    client_id = oauth.register_client({
        "client_name": "ChatGPT test",
        "redirect_uris": ["https://chatgpt.com/connector_platform_oauth_redirect"],
    })["client_id"]
    initial = oauth._new_token_pair(
        client_id=client_id, subject="owner",
        scope="experiments:read offline_access", resource=settings.resource,
    )
    pair_entered = threading.Event()
    allow_pair_to_finish = threading.Event()
    revoke_transaction_acquired = threading.Event()
    original_new_pair = oauth._new_token_pair
    original_transaction = store.transaction
    errors = []
    refreshed = []

    @contextmanager
    def observe_revoke_transaction():
        if threading.current_thread().name == "oauth-revoke-race":
            with original_transaction() as connection:
                revoke_transaction_acquired.set()
                yield connection
        else:
            with original_transaction() as connection:
                yield connection

    def pause_replacement_pair(**kwargs):
        pair_entered.set()
        if not allow_pair_to_finish.wait(timeout=5):
            raise TimeoutError("test did not release replacement token pair")
        return original_new_pair(**kwargs)

    monkeypatch.setattr(store, "transaction", observe_revoke_transaction)
    monkeypatch.setattr(oauth, "_new_token_pair", pause_replacement_pair)

    def refresh():
        try:
            refreshed.append(oauth.token({
                "grant_type": "refresh_token", "client_id": client_id,
                "refresh_token": initial["refresh_token"], "resource": settings.resource,
            }))
        except Exception as exc:  # surface worker-thread failures in the test thread
            errors.append(exc)

    def revoke():
        try:
            oauth.revoke({"client_id": client_id, "token": initial["refresh_token"]})
        except Exception as exc:
            errors.append(exc)

    refresh_thread = threading.Thread(target=refresh, name="oauth-refresh-race")
    refresh_thread.start()
    assert pair_entered.wait(timeout=5)
    revoke_thread = threading.Thread(target=revoke, name="oauth-revoke-race")
    revoke_thread.start()
    # Give the revoker a chance to reach BEGIN IMMEDIATE while rotation still
    # owns the write transaction. With split transactions it acquires and
    # completes in this gap, before replacement rows exist.
    time.sleep(0.05)
    blocked_until_rotation_commits = not revoke_transaction_acquired.is_set()
    allow_pair_to_finish.set()
    refresh_thread.join(timeout=5)
    revoke_thread.join(timeout=5)

    assert not refresh_thread.is_alive() and not revoke_thread.is_alive()
    assert not errors
    assert blocked_until_rotation_commits
    assert revoke_transaction_acquired.is_set()
    assert len(refreshed) == 1
    with pytest.raises(GatewayError) as error:
        oauth.verify_access(refreshed[0]["access_token"])
    assert error.value.code == "invalid_token"
    with pytest.raises(GatewayError) as error:
        oauth.token({
            "grant_type": "refresh_token", "client_id": client_id,
            "refresh_token": refreshed[0]["refresh_token"], "resource": settings.resource,
        })
    assert error.value.code == "invalid_grant"


def test_refresh_rotation_rolls_back_revocation_if_new_pair_insert_fails(tmp_path, monkeypatch):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'refresh-atomic.db'}",
        public_url="https://gateway.example",
    )
    store = Store(settings.database_url)
    store.initialize()
    auth = Auth(settings, store=store)
    local = auth.local
    client_id = local.register_client({
        "redirect_uris": ["https://chatgpt.com/connector_platform_oauth_redirect"],
    })["client_id"]
    original = local._new_token_pair(
        client_id=client_id, subject="owner", scope="experiments:read offline_access",
        resource=settings.resource,
    )
    real_insert = local._insert_token

    def fail_refresh_insert(connection, raw, **kwargs):
        if kwargs["kind"] == "refresh":
            raise RuntimeError("injected token persistence failure")
        return real_insert(connection, raw, **kwargs)

    monkeypatch.setattr(local, "_insert_token", fail_refresh_insert)
    with pytest.raises(RuntimeError, match="injected token persistence failure"):
        local.token({
            "grant_type": "refresh_token", "client_id": client_id,
            "refresh_token": original["refresh_token"], "resource": settings.resource,
        })

    monkeypatch.setattr(local, "_insert_token", real_insert)
    with store.engine.connect() as connection:
        tokens = connection.execute(select(oauth_tokens.c.kind, oauth_tokens.c.revoked)).all()
    assert sorted(tokens, key=lambda row: row.kind) == [
        ("access", False), ("refresh", False),
    ]

    retried = local.token({
        "grant_type": "refresh_token", "client_id": client_id,
        "refresh_token": original["refresh_token"], "resource": settings.resource,
    })
    assert retried["refresh_token"] != original["refresh_token"]


def test_authorized_dcr_client_survives_expired_refresh_grant_for_reauthorization(tmp_path, monkeypatch):
    now = [1_800_000_000]
    monkeypatch.setattr("gpu_gateway.local_oauth.time.time", lambda: now[0])
    monkeypatch.setattr("gpu_gateway.local_owner_auth.time.time", lambda: now[0])
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'rolling-client.db'}",
        public_url="https://gateway.example",
    )
    store = Store(settings.database_url)
    store.initialize()
    auth = Auth(settings, store=store)
    owner_auth = auth.owner_auth
    local = auth.local
    owner_auth.seed_bootstrap("setup-token")
    owner_auth.bootstrap_admin("setup-token", "correct horse battery staple")
    owner_session = owner_auth.login("correct horse battery staple", "a" * 64)
    client = local.register_client({
        "client_name": "ChatGPT rolling refresh",
        "redirect_uris": ["https://chatgpt.com/connector_platform_oauth_redirect"],
    })
    client_id = client["client_id"]
    verifier = secrets.token_urlsafe(48)
    params = {
        "response_type": "code", "client_id": client_id,
        "redirect_uri": "https://chatgpt.com/connector_platform_oauth_redirect",
        "scope": "experiments:read offline_access", "resource": settings.resource,
        "state": "rolling-refresh", "code_challenge": challenge(verifier),
        "code_challenge_method": "S256",
    }
    with pytest.raises(GatewayError) as missing_consent:
        local.authorize(params, owner_session.token)
    assert missing_consent.value.code == "csrf_failed"
    with pytest.raises(GatewayError) as missing_decision:
        local.authorize(params, owner_session.token, owner_session.csrf)
    assert missing_decision.value.code == "consent_required"
    code = local.authorize(params, owner_session.token, owner_session.csrf, "approve")
    tokens = local.token({
        "grant_type": "authorization_code", "client_id": client_id,
        "code": code, "redirect_uri": params["redirect_uri"],
        "code_verifier": verifier, "resource": settings.resource,
    })

    with store.engine.connect() as connection:
        assert connection.execute(select(oauth_clients.c.persistent).where(
            oauth_clients.c.client_id == client_id
        )).scalar_one() is True

    # ChatGPT can keep using a connection whose refresh grant went idle. The
    # same registered client must still be valid when the owner reauthorizes.
    now[0] += 31 * 86400
    assert local._client(client_id)["client_id"] == client_id
    renewed_session = owner_auth.login("correct horse battery staple", "a" * 64)
    new_verifier = secrets.token_urlsafe(48)
    params["state"] = "reauthorization"
    params["code_challenge"] = challenge(new_verifier)
    code = local.authorize(params, renewed_session.token, renewed_session.csrf, "approve")
    renewed = local.token({
        "grant_type": "authorization_code", "client_id": client_id,
        "code": code, "redirect_uri": params["redirect_uri"],
        "code_verifier": new_verifier, "resource": settings.resource,
    })
    assert renewed["refresh_token"] != tokens["refresh_token"]


def test_revocation_remains_available_after_persistence_remediation(tmp_path, monkeypatch):
    now = [1_800_000_000]
    monkeypatch.setattr("gpu_gateway.local_oauth.time.time", lambda: now[0])
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'revocation-after-v13.db'}",
                        public_url="https://gateway.example")
    store = Store(settings.database_url)
    store.initialize()
    local = Auth(settings, store=store).local
    client_id = local.register_client({
        "client_name": "Migrated consented client",
        "redirect_uris": ["https://chatgpt.com/connector_platform_oauth_redirect"],
    })["client_id"]
    tokens = local._new_token_pair(
        client_id=client_id, subject="owner",
        scope="experiments:read offline_access", resource=settings.resource,
    )
    with store.engine.begin() as connection:
        connection.execute(update(oauth_clients).where(
            oauth_clients.c.client_id == client_id
        ).values(expires_at=now[0] - 1, persistent=False))

    local.revoke({"client_id": client_id, "token": tokens["refresh_token"]})
    with store.engine.connect() as connection:
        assert all(connection.execute(select(oauth_tokens.c.revoked).where(
            oauth_tokens.c.client_id == client_id
        )).scalars())
