"""OAuth source and global abuse-limit contracts."""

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
from gpu_gateway.service import ExperimentService, GatewayError
from gpu_gateway.store import Store
from local_oauth_test_support import challenge


def test_local_oauth_failed_login_source_limit_and_expiry(tmp_path, monkeypatch):
    now = [1_800_000_000]
    monkeypatch.setattr("gpu_gateway.local_oauth.time.time", lambda: now[0])
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'rate-limit.db'}",
        public_url="https://gateway.example",
    )
    store = Store(settings.database_url)
    store.initialize()
    auth = Auth(settings, store=store)
    auth.owner_auth.seed_bootstrap("one-time-setup", ttl_seconds=600)
    auth.owner_auth.bootstrap_admin("one-time-setup", "correct horse battery staple")

    source_a, source_b = "a" * 64, "b" * 64
    for _ in range(5):
        with pytest.raises(GatewayError) as error:
            auth.owner_auth.login("incorrect password", source_a)
        assert error.value.code == "invalid_credentials"
        now[0] += 1

    # A separately constructed auth facade shares the source budget.
    second_auth = Auth(settings, store=Store(settings.database_url))
    with pytest.raises(GatewayError) as error:
        second_auth.owner_auth.login("incorrect password", source_a)
    assert error.value.code == "login_rate_limited"
    with pytest.raises(GatewayError) as retry:
        second_auth.owner_auth.login("incorrect password", source_a)
    assert retry.value.headers["Retry-After"] == "300"

    # A different source remains able to authenticate while source A is limited.
    session = second_auth.owner_auth.login("correct horse battery staple", source_b)
    assert second_auth.owner_auth.session(session.token)["sub"] == "owner"

    now[0] += 301
    with pytest.raises(GatewayError) as error:
        second_auth.owner_auth.login("incorrect password", source_a)
    assert error.value.code == "invalid_credentials"


def test_local_oauth_global_budget_bounds_rotating_sources(tmp_path, monkeypatch):
    now = [1_800_000_000]
    monkeypatch.setattr("gpu_gateway.local_oauth.time.time", lambda: now[0])
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'global-login-budget.db'}",
                        public_url="https://gateway.example")
    store = Store(settings.database_url)
    store.initialize()
    local = Auth(settings, store=store).owner_auth
    local.seed_bootstrap("one-time-setup", ttl_seconds=600)
    local.bootstrap_admin("one-time-setup", "correct horse battery staple")

    for index in range(4):
        with pytest.raises(GatewayError) as error:
            local.login("bad password", f"{index:064x}")
        assert error.value.code == "invalid_credentials"
    with pytest.raises(GatewayError) as error:
        local.login("bad password", "f" * 64)
    assert error.value.code == "login_busy"
    assert error.value.headers["Retry-After"] == "1"

    now[0] += 1
    with pytest.raises(GatewayError) as error:
        local.login("bad password", "f" * 64)
    assert error.value.code == "invalid_credentials"
