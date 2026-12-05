"""PostgreSQL forward-migration and legacy-data contracts."""
import os
import time
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, select, text, update
from sqlalchemy.engine import make_url

from gpu_gateway.local_oauth import oauth_clients, oauth_tokens
from gpu_gateway.migrations import SCHEMA_VERSION, migrate, migration_status, schema_version
from gpu_gateway.run_schema import control
from gpu_gateway.store import Store
from test_migrations import _legacy_v1

def test_postgres_v4_to_current_additive_recovery_oauth_and_provider_evidence():
    url = os.environ.get('GATEWAY_TEST_DATABASE_URL')
    if not url:
        pytest.skip('requires a dedicated PostgreSQL test database')
    store = Store(url)
    store.initialize()
    worker_seen = int(time.time())
    with store.engine.begin() as connection:
        connection.execute(update(control).where(control.c.id == 1).values(worker_seen_at=worker_seen))
        connection.exec_driver_sql('ALTER TABLE gateway_control_v1 DROP COLUMN supervisor_seen_at')
        connection.exec_driver_sql('ALTER TABLE gateway_runs_v1 DROP COLUMN last_observed_at')
        connection.exec_driver_sql('ALTER TABLE gateway_oauth_tokens_v1 DROP COLUMN grant_id')
        connection.exec_driver_sql(
            'DROP FUNCTION IF EXISTS gpu_control_lock_provider_observation(text)')
        connection.exec_driver_sql('DROP TABLE gateway_provider_observations_v1')
        connection.execute(update(schema_version).where(schema_version.c.id == 1).values(version=4))

    assert migrate(store.engine) == SCHEMA_VERSION
    with store.engine.connect() as connection:
        assert connection.execute(select(schema_version.c.version)).scalar_one() == SCHEMA_VERSION
        row = connection.execute(select(control.c.worker_seen_at, control.c.supervisor_seen_at)
                                 .where(control.c.id == 1)).one()
    assert row == (worker_seen, 0)
    with store.engine.connect() as connection:
        assert "last_observed_at" in {column["name"] for column in
                                       inspect(connection).get_columns("gateway_runs_v1")}
        assert "grant_id" in {column["name"] for column in
                              inspect(connection).get_columns("gateway_oauth_tokens_v1")}
        assert {column["name"] for column in
                inspect(connection).get_columns("gateway_provider_observations_v1")} == {
                    "provider", "version", "observed_at", "expires_at", "envelope", "envelope_sha256",
                }
    store.engine.dispose()



def test_postgres_v1_to_current_preserves_legacy_run_and_oauth_rows():
    """Exercise the complete production upgrade path from unversioned v1."""
    url = os.environ.get('GATEWAY_TEST_DATABASE_URL')
    if not url:
        pytest.skip('requires a dedicated PostgreSQL test database')

    admin = create_engine(url)
    schema = f"migration_{uuid4().hex}"
    with admin.begin() as connection:
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')

    scoped_url = make_url(url).set(query={
        **make_url(url).query,
        'options': f'-csearch_path={schema}',
    })
    engine = create_engine(scoped_url)
    try:
        _legacy_v1(engine)

        status = migration_status(engine)
        assert status["supported"] is True
        assert status["current_version"] == 1
        assert status["target_version"] == SCHEMA_VERSION
        assert status["migration_required"] is True
        assert status["planned_versions"] == list(range(2, SCHEMA_VERSION + 1))
        with engine.connect() as connection:
            assert "gateway_schema_version" not in inspect(connection).get_table_names()
            assert connection.execute(text(
                'SELECT token_hash FROM gateway_oauth_tokens_v1'
            )).scalar_one() == 'secret-hash'

        assert migrate(engine) == SCHEMA_VERSION
        assert migrate(engine) == SCHEMA_VERSION
        # Preserve the password when constructing the store's second engine.
        store = Store(scoped_url.render_as_string(hide_password=False))
        store.initialize()

        row = store.read('0123456789abcdef0123456789abcdef')
        assert row['owner'] == 'owner-a'
        assert row['idempotency_key'] == 'stable-key'
        assert row['fingerprint'] == 'plan-fingerprint'
        assert row['plan'] == {'schema_version': 1}
        assert row['handle'] == {'id': 'provider-id'}
        assert row['result'] == {'simulation': True}
        assert row['state'] == 'succeeded'
        assert row['cleanup_state'] == 'unknown'
        with engine.connect() as connection:
            assert connection.execute(text(
                'SELECT token_hash FROM gateway_oauth_tokens_v1'
            )).scalar_one() == 'secret-hash'
            assert connection.execute(select(schema_version.c.version)).scalar_one() == SCHEMA_VERSION
            assert 'grant_id' in {column['name'] for column in
                                  inspect(connection).get_columns('gateway_oauth_tokens_v1')}
            assert {column['name'] for column in
                    inspect(connection).get_columns('gateway_provider_observations_v1')} == {
                        'provider', 'version', 'observed_at', 'expires_at', 'envelope',
                        'envelope_sha256',
                    }
        store.engine.dispose()
    finally:
        engine.dispose()
        with admin.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        admin.dispose()



def test_postgres_v8_oauth_client_migration_does_not_infer_consent():
    url = os.environ.get('GATEWAY_TEST_DATABASE_URL')
    if not url:
        pytest.skip('requires a dedicated PostgreSQL test database')

    admin = create_engine(url)
    schema = f"oauth_migration_{uuid4().hex}"
    with admin.begin() as connection:
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    scoped_url = make_url(url).set(query={
        **make_url(url).query,
        'options': f'-csearch_path={schema}',
    })
    store = Store(scoped_url.render_as_string(hide_password=False))
    try:
        store.initialize()
        client_id = "mcp_existing_postgres_client"
        with store.engine.begin() as connection:
            connection.execute(oauth_clients.insert().values(
                client_id=client_id,
                redirect_uris=["https://chatgpt.com/connector_platform_oauth_redirect"],
                client_name="Existing ChatGPT connection", created_at=1,
                expires_at=100, persistent=False,
            ))
            connection.execute(oauth_tokens.insert().values(
                token_hash="a" * 64, kind="refresh", client_id=client_id,
                subject="owner", scope="experiments:read offline_access",
                resource="https://gateway.example/mcp", expires_at=50,
                created_at=1, revoked=True, grant_id="b" * 64,
            ))
            connection.exec_driver_sql(
                'ALTER TABLE "gateway_oauth_clients_v1" DROP COLUMN "persistent"')
            connection.execute(schema_version.update().values(version=8))

        assert migrate(store.engine) == SCHEMA_VERSION
        with store.engine.connect() as connection:
            assert connection.execute(select(oauth_clients.c.persistent).where(
                oauth_clients.c.client_id == client_id
            )).scalar_one() is False
    finally:
        store.engine.dispose()
        with admin.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        admin.dispose()



def test_postgres_v12_migration_revokes_legacy_inferred_persistence():
    url = os.environ.get('GATEWAY_TEST_DATABASE_URL')
    if not url:
        pytest.skip('requires a dedicated PostgreSQL test database')

    admin = create_engine(url)
    schema = f"oauth_v12_remediation_{uuid4().hex}"
    with admin.begin() as connection:
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    scoped_url = make_url(url).set(query={
        **make_url(url).query,
        'options': f'-csearch_path={schema}',
    })
    store = Store(scoped_url.render_as_string(hide_password=False))
    try:
        store.initialize()
        client_id = "mcp_legacy_inferred_postgres"
        with store.engine.begin() as connection:
            connection.execute(oauth_clients.insert().values(
                client_id=client_id,
                redirect_uris=["https://chatgpt.com/connector_platform_oauth_redirect"],
                client_name="Legacy inferred client", created_at=1,
                expires_at=100, persistent=True,
            ))
            connection.execute(schema_version.update().values(version=12))

        assert migrate(store.engine) == SCHEMA_VERSION
        with store.engine.connect() as connection:
            assert connection.execute(select(oauth_clients.c.persistent).where(
                oauth_clients.c.client_id == client_id
            )).scalar_one() is False
    finally:
        store.engine.dispose()
        with admin.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        admin.dispose()
