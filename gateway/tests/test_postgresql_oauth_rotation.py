"""PostgreSQL OAuth refresh-token concurrency and rollback contracts."""
import hashlib
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from uuid import uuid4

import pytest
from sqlalchemy import select, text

from gpu_gateway.config import Settings
from gpu_gateway.local_oauth import LocalOAuth, oauth_tokens
from gpu_gateway.local_owner_auth import LocalOwnerAuth
from gpu_gateway.service import GatewayError
from gpu_gateway.store import Store

def test_postgres_refresh_rotation_and_grant_revocation_race():
    url = os.environ.get('GATEWAY_TEST_DATABASE_URL')
    if not url:
        pytest.skip('requires a dedicated PostgreSQL test database')
    settings = Settings(database_url=url, public_url='https://gateway.example')
    store = Store(url)
    store.initialize()
    oauth = LocalOAuth(settings, store, LocalOwnerAuth(store))
    client_id = oauth.register_client({
        'client_name': 'ChatGPT race ' + uuid4().hex,
        'redirect_uris': ['https://chatgpt.com/connector_platform_oauth_redirect'],
    })['client_id']
    initial = oauth._new_token_pair(
        client_id=client_id, subject='owner',
        scope='experiments:read offline_access', resource=settings.resource,
    )
    pair_entered = threading.Event()
    allow_pair_to_finish = threading.Event()
    errors = []
    refreshed = []
    original_new_pair = oauth._new_token_pair

    def pause_replacement_pair(**kwargs):
        pair_entered.set()
        if not allow_pair_to_finish.wait(timeout=10):
            raise TimeoutError('test did not release replacement token pair')
        return original_new_pair(**kwargs)

    oauth._new_token_pair = pause_replacement_pair

    def refresh():
        try:
            refreshed.append(oauth.token({
                'grant_type': 'refresh_token', 'client_id': client_id,
                'refresh_token': initial['refresh_token'], 'resource': settings.resource,
            }))
        except Exception as exc:
            errors.append(exc)

    def revoke():
        try:
            oauth.revoke({'client_id': client_id, 'token': initial['refresh_token']})
        except Exception as exc:
            errors.append(exc)

    refresh_thread = threading.Thread(target=refresh, name='postgres-oauth-refresh')
    refresh_thread.start()
    assert pair_entered.wait(timeout=10)
    revoke_started = threading.Event()

    def revoke_with_signal():
        revoke_started.set()
        revoke()

    revoke_thread = threading.Thread(target=revoke_with_signal, name='postgres-oauth-revoke')
    revoke_thread.start()
    assert revoke_started.wait(timeout=5)
    # Let the revoke query reach the row lock while the refresh transaction is
    # paused after consuming the old token but before writing replacement rows.
    time.sleep(0.1)
    allow_pair_to_finish.set()
    refresh_thread.join(timeout=10)
    revoke_thread.join(timeout=10)
    assert not refresh_thread.is_alive() and not revoke_thread.is_alive()
    assert not errors
    assert len(refreshed) == 1

    token_hashes = [hashlib.sha256(value.encode()).hexdigest() for value in (
        initial['refresh_token'], refreshed[0]['access_token'], refreshed[0]['refresh_token'],
    )]
    with store.engine.connect() as connection:
        revoked = connection.execute(select(oauth_tokens.c.revoked).where(
            oauth_tokens.c.token_hash.in_(token_hashes)
        )).scalars().all()
    assert len(revoked) == 3 and all(revoked)
    store.engine.dispose()



def test_postgres_revoking_rotated_predecessor_blocks_current_refresh(monkeypatch):
    url = os.environ.get('GATEWAY_TEST_DATABASE_URL')
    if not url:
        pytest.skip('requires a dedicated PostgreSQL test database')
    settings = Settings(database_url=url, public_url='https://gateway.example')
    store = Store(url)
    store.initialize()
    oauth = LocalOAuth(settings, store, LocalOwnerAuth(store))
    client_id = oauth.register_client({
        'client_name': 'ChatGPT predecessor race ' + uuid4().hex,
        'redirect_uris': ['https://chatgpt.com/connector_platform_oauth_redirect'],
    })['client_id']
    predecessor = oauth._new_token_pair(
        client_id=client_id, subject='owner',
        scope='experiments:read offline_access', resource=settings.resource,
    )
    current = oauth.token({
        'grant_type': 'refresh_token', 'client_id': client_id,
        'refresh_token': predecessor['refresh_token'], 'resource': settings.resource,
    })

    pair_entered = threading.Event()
    allow_pair_to_finish = threading.Event()
    revoke_transaction_entered = threading.Event()
    revoke_backend_pids = []
    original_new_pair = oauth._new_token_pair
    original_transaction = store.transaction
    errors = []
    successor = []

    def pause_replacement_pair(**kwargs):
        pair_entered.set()
        if not allow_pair_to_finish.wait(timeout=10):
            raise TimeoutError('test did not release current token rotation')
        return original_new_pair(**kwargs)

    @contextmanager
    def track_revocation_backend():
        with original_transaction() as connection:
            if threading.current_thread().name == 'postgres-oauth-predecessor-revoke':
                revoke_backend_pids.append(connection.execute(
                    text('SELECT pg_backend_pid()')).scalar_one())
                revoke_transaction_entered.set()
            yield connection

    monkeypatch.setattr(oauth, '_new_token_pair', pause_replacement_pair)
    monkeypatch.setattr(store, 'transaction', track_revocation_backend)

    def refresh_current():
        try:
            successor.append(oauth.token({
                'grant_type': 'refresh_token', 'client_id': client_id,
                'refresh_token': current['refresh_token'], 'resource': settings.resource,
            }))
        except Exception as exc:
            errors.append(exc)

    def revoke_predecessor():
        try:
            oauth.revoke({'client_id': client_id, 'token': predecessor['refresh_token']})
        except Exception as exc:
            errors.append(exc)

    refresh_thread = threading.Thread(target=refresh_current, name='postgres-oauth-current-refresh')
    refresh_thread.start()
    assert pair_entered.wait(timeout=10)
    revoke_thread = threading.Thread(target=revoke_predecessor,
                                     name='postgres-oauth-predecessor-revoke')
    revoke_thread.start()
    assert revoke_transaction_entered.wait(timeout=5)

    # Verify the revoker is blocked on the grant-family lock, not merely that
    # its Python thread was scheduled before the refresh was released.
    blocked_on_lock = False
    for _ in range(200):
        with store.engine.connect() as connection:
            wait_type = connection.execute(text(
                'SELECT wait_event_type FROM pg_stat_activity WHERE pid = :pid'
            ), {'pid': revoke_backend_pids[0]}).scalar_one_or_none()
        if wait_type == 'Lock':
            blocked_on_lock = True
            break
        time.sleep(0.025)
    allow_pair_to_finish.set()
    refresh_thread.join(timeout=10)
    revoke_thread.join(timeout=10)
    assert blocked_on_lock
    assert not refresh_thread.is_alive() and not revoke_thread.is_alive()
    assert not errors and len(successor) == 1

    raw_tokens = [predecessor['access_token'], predecessor['refresh_token'],
                  current['access_token'], current['refresh_token'],
                  successor[0]['access_token'], successor[0]['refresh_token']]
    token_hashes = [hashlib.sha256(value.encode()).hexdigest() for value in raw_tokens]
    with store.engine.connect() as connection:
        revoked = connection.execute(select(oauth_tokens.c.revoked).where(
            oauth_tokens.c.token_hash.in_(token_hashes)
        )).scalars().all()
    assert len(revoked) == 6 and all(revoked)
    store.engine.dispose()



def test_postgres_refresh_token_can_only_be_consumed_once_concurrently():
    url = os.environ.get('GATEWAY_TEST_DATABASE_URL')
    if not url:
        pytest.skip('requires a dedicated PostgreSQL test database')
    settings = Settings(database_url=url)
    store = Store(url); store.initialize()
    oauth = LocalOAuth(settings, store, LocalOwnerAuth(store))
    registered = oauth.register_client({
        'client_name': 'refresh-race-' + uuid4().hex,
        'redirect_uris': ['https://chatgpt.com/connector_platform_oauth_redirect'],
    })
    client_id = registered['client_id']
    original = oauth._new_token_pair(
        client_id=client_id, subject='owner',
        scope='experiments:read offline_access', resource=settings.resource,
    )
    barrier = threading.Barrier(2)

    def refresh_once():
        barrier.wait(timeout=10)
        try:
            return ('success', oauth.token({
                'grant_type': 'refresh_token', 'client_id': client_id,
                'refresh_token': original['refresh_token'], 'resource': settings.resource,
            }))
        except GatewayError as error:
            return ('error', error.code)

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: refresh_once(), range(2)))
        successes = [value for status, value in outcomes if status == 'success']
        errors = [value for status, value in outcomes if status == 'error']
        assert len(successes) == 1
        assert errors == ['invalid_grant']
        with store.engine.connect() as connection:
            rows = connection.execute(select(oauth_tokens.c.kind, oauth_tokens.c.revoked).where(
                oauth_tokens.c.client_id == client_id
            )).all()
        assert sorted((kind, revoked) for kind, revoked in rows) == [
            ('access', False), ('access', False), ('refresh', False), ('refresh', True),
        ]
    finally:
        store.engine.dispose()



def test_postgres_refresh_rotation_rolls_back_if_replacement_insert_fails(monkeypatch):
    url = os.environ.get('GATEWAY_TEST_DATABASE_URL')
    if not url:
        pytest.skip('requires a dedicated PostgreSQL test database')
    settings = Settings(database_url=url)
    store = Store(url); store.initialize()
    oauth = LocalOAuth(settings, store, LocalOwnerAuth(store))
    registered = oauth.register_client({
        'client_name': 'refresh-rollback-' + uuid4().hex,
        'redirect_uris': ['https://chatgpt.com/connector_platform_oauth_redirect'],
    })
    client_id = registered['client_id']
    original = oauth._new_token_pair(
        client_id=client_id, subject='owner',
        scope='experiments:read offline_access', resource=settings.resource,
    )
    real_insert = oauth._insert_token

    def fail_replacement_refresh(connection, raw, **kwargs):
        if kwargs['kind'] == 'refresh':
            raise RuntimeError('injected PostgreSQL refresh insert failure')
        return real_insert(connection, raw, **kwargs)

    monkeypatch.setattr(oauth, '_insert_token', fail_replacement_refresh)
    try:
        with pytest.raises(RuntimeError, match='injected PostgreSQL refresh insert failure'):
            oauth.token({
                'grant_type': 'refresh_token', 'client_id': client_id,
                'refresh_token': original['refresh_token'], 'resource': settings.resource,
            })

        with store.engine.connect() as connection:
            rows = connection.execute(select(oauth_tokens.c.kind, oauth_tokens.c.revoked).where(
                oauth_tokens.c.client_id == client_id
            )).all()
        assert sorted((kind, revoked) for kind, revoked in rows) == [
            ('access', False), ('refresh', False),
        ]

        monkeypatch.setattr(oauth, '_insert_token', real_insert)
        rotated = oauth.token({
            'grant_type': 'refresh_token', 'client_id': client_id,
            'refresh_token': original['refresh_token'], 'resource': settings.resource,
        })
        assert rotated['refresh_token'] != original['refresh_token']
    finally:
        store.engine.dispose()
