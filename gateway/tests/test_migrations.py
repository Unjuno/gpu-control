import time

import pytest
from sqlalchemy import create_engine, inspect, select, text, update

from gpu_gateway.auth import Auth
from gpu_gateway.config import Settings
from gpu_gateway.migrations import (
    SCHEMA_VERSION, UnsupportedSchemaVersion, migrate, migration_status,
    schema_version,
)
from gpu_gateway.local_oauth import (
    _sha, oauth_clients, oauth_codes, oauth_tokens,
)
from gpu_gateway.service import GatewayError
from gpu_gateway.store import Store


def _legacy_v1(engine):
    with engine.begin() as connection:
        connection.exec_driver_sql("""
            CREATE TABLE gateway_runs_v1 (
                id VARCHAR(40) PRIMARY KEY, owner VARCHAR(128) NOT NULL,
                idempotency_key VARCHAR(128) NOT NULL, request_hash VARCHAR(64) NOT NULL,
                fingerprint VARCHAR(64) NOT NULL, plan JSON NOT NULL,
                state VARCHAR(32) NOT NULL, created_at INTEGER NOT NULL,
                started_at INTEGER NOT NULL, approved_until INTEGER NOT NULL,
                approval_id VARCHAR(64) NOT NULL, handle JSON, result JSON,
                error TEXT NOT NULL, lease_until INTEGER NOT NULL,
                lease_token VARCHAR(64) NOT NULL, cancel_requested BOOLEAN NOT NULL,
                slot_reserved BOOLEAN NOT NULL,
                CONSTRAINT gateway_owner_request_v1 UNIQUE(owner, idempotency_key)
            )
        """)
        connection.exec_driver_sql("""
            INSERT INTO gateway_runs_v1 VALUES (
                '0123456789abcdef0123456789abcdef', 'owner-a', 'stable-key',
                'request-hash', 'plan-fingerprint', '{"schema_version":1}',
                'succeeded', 100, 110, 0, '', '{"id":"provider-id"}',
                '{"simulation":true}', '', 0, '', FALSE, FALSE
            )
        """)
        connection.exec_driver_sql("""
            CREATE TABLE gateway_oauth_tokens_v1 (
                token_hash VARCHAR(64) PRIMARY KEY, kind VARCHAR(16) NOT NULL,
                client_id VARCHAR(128) NOT NULL, subject VARCHAR(64) NOT NULL,
                scope TEXT NOT NULL, resource TEXT NOT NULL, expires_at INTEGER NOT NULL,
                created_at INTEGER NOT NULL, revoked BOOLEAN NOT NULL
            )
        """)
        connection.exec_driver_sql("""
            INSERT INTO gateway_oauth_tokens_v1 VALUES
            ('secret-hash', 'refresh', 'client', 'owner', 'scope', 'resource', 200, 50, FALSE)
        """)
        connection.exec_driver_sql("""
            CREATE TABLE gateway_control_v1 (
                id INTEGER PRIMARY KEY, active_count INTEGER NOT NULL,
                worker_seen_at INTEGER NOT NULL
            )
        """)
        connection.exec_driver_sql("INSERT INTO gateway_control_v1 VALUES (1, 0, 123)")


def test_v1_rows_and_oauth_tokens_survive_idempotent_migration(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    _legacy_v1(engine)

    assert migrate(engine) == SCHEMA_VERSION
    assert migrate(engine) == SCHEMA_VERSION
    store = Store(str(engine.url))
    store.initialize()

    row = store.read("0123456789abcdef0123456789abcdef")
    assert row["owner"] == "owner-a"
    assert row["idempotency_key"] == "stable-key"
    assert row["fingerprint"] == "plan-fingerprint"
    assert row["plan"] == {"schema_version": 1}
    assert row["handle"] == {"id": "provider-id"}
    assert row["result"] == {"simulation": True}
    assert row["state"] == "succeeded"
    assert row["record_version"] == 1
    assert row["cleanup_state"] == "unknown"
    assert row["finished_at"] is None
    assert row["admission"] is None
    assert row["attempt"] == 0
    assert row["submission_intent"] is None
    assert row["last_observed_at"] is None
    with engine.connect() as connection:
        assert connection.execute(text("SELECT token_hash FROM gateway_oauth_tokens_v1")).scalar_one() == "secret-hash"
        assert connection.execute(text("SELECT worker_seen_at, supervisor_seen_at FROM gateway_control_v1 WHERE id=1")).one() == (123, 0)
        assert "grant_id" in {column["name"] for column in inspect(connection).get_columns("gateway_oauth_tokens_v1")}
    engine.dispose()


def test_migration_status_is_read_only_for_unversioned_v1(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy-preflight.db'}")
    _legacy_v1(engine)
    tables_before = set(inspect(engine).get_table_names())

    status = migration_status(engine)

    assert status == {
        "supported": True,
        "reason": None,
        "current_version": 1,
        "target_version": SCHEMA_VERSION,
        "migration_required": True,
        "planned_versions": list(range(2, SCHEMA_VERSION + 1)),
    }
    assert set(inspect(engine).get_table_names()) == tables_before
    with engine.connect() as connection:
        assert "gateway_schema_version" not in inspect(connection).get_table_names()
        assert connection.execute(text(
            "SELECT token_hash FROM gateway_oauth_tokens_v1"
        )).scalar_one() == "secret-hash"
    engine.dispose()


def test_migration_status_marks_current_database_without_pending_steps(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'current-preflight.db'}")
    store.initialize()

    status = migration_status(store.engine)

    assert status["supported"] is True
    assert status["current_version"] == SCHEMA_VERSION
    assert status["target_version"] == SCHEMA_VERSION
    assert status["migration_required"] is False
    assert status["planned_versions"] == []
    store.engine.dispose()


def test_migration_status_does_not_create_missing_sqlite_database(tmp_path):
    database_path = tmp_path / "not-created.db"
    engine = create_engine(f"sqlite:///{database_path}")

    status = migration_status(engine)

    assert status["supported"] is True
    assert status["current_version"] == 0
    assert status["target_version"] == SCHEMA_VERSION
    assert status["migration_required"] is True
    assert status["planned_versions"] == list(range(1, SCHEMA_VERSION + 1))
    assert database_path.exists() is False
    engine.dispose()


def test_migration_status_rejects_unknown_future_version_without_writes(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'future-preflight.db'}")
    store.initialize()
    with store.engine.begin() as connection:
        connection.execute(update(schema_version).where(
            schema_version.c.id == 1).values(version=99))
    tables_before = set(inspect(store.engine).get_table_names())

    status = migration_status(store.engine)

    assert status == {
        "supported": False,
        "reason": "unsupported_schema_version",
        "current_version": 99,
        "target_version": SCHEMA_VERSION,
        "migration_required": None,
        "planned_versions": [],
    }
    with store.engine.connect() as connection:
        assert connection.execute(select(schema_version.c.version)).scalar_one() == 99
    assert set(inspect(store.engine).get_table_names()) == tables_before
    store.engine.dispose()


def test_migration_status_rejects_malformed_version_table_without_writes(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'malformed-preflight.db'}")
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE gateway_schema_version (id INTEGER PRIMARY KEY)"
        )
    tables_before = set(inspect(engine).get_table_names())

    status = migration_status(engine)

    assert status == {
        "supported": False,
        "reason": "invalid_schema_version_table",
        "current_version": None,
        "target_version": SCHEMA_VERSION,
        "migration_required": None,
        "planned_versions": [],
    }
    assert set(inspect(engine).get_table_names()) == tables_before
    with engine.connect() as connection:
        assert {column["name"] for column in
                inspect(connection).get_columns("gateway_schema_version")} == {"id"}
    engine.dispose()


def test_fresh_database_migrates_before_table_creation(tmp_path):
    database = f"sqlite:///{tmp_path / 'fresh.db'}"
    store = Store(database)
    assert migrate(store.engine) == SCHEMA_VERSION
    store.initialize()
    assert store.read("no-such-run") is None
    engine = store.engine
    engine.dispose()


def test_v6_migration_adds_oauth_grant_id_without_rewriting_existing_tokens(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'v6.db'}")
    store.initialize()
    with store.engine.begin() as connection:
        connection.exec_driver_sql('ALTER TABLE gateway_oauth_tokens_v1 DROP COLUMN "grant_id"')
        connection.exec_driver_sql("""
            INSERT INTO gateway_oauth_tokens_v1
            (token_hash, kind, client_id, subject, scope, resource, expires_at, created_at, revoked)
            VALUES ('token-hash', 'refresh', 'client', 'owner', 'offline_access',
                    'https://gateway.example/mcp', 1000, 10, 0)
        """)
        connection.execute(schema_version.update().values(version=6))

    assert migrate(store.engine) == SCHEMA_VERSION
    assert migrate(store.engine) == SCHEMA_VERSION
    with store.engine.connect() as connection:
        assert connection.execute(select(schema_version.c.version)).scalar_one() == SCHEMA_VERSION
        assert "grant_id" in {column["name"] for column in
                              inspect(store.engine).get_columns("gateway_oauth_tokens_v1")}
        token = connection.exec_driver_sql(
            "SELECT token_hash, grant_id FROM gateway_oauth_tokens_v1"
        ).one()
        assert token == ("token-hash", None)
    store.engine.dispose()


def test_unknown_future_schema_fails_closed(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'future.db'}")
    schema_version.create(engine)
    with engine.begin() as connection:
        connection.execute(schema_version.insert().values(id=1, version=99))

    try:
        migrate(engine)
    except UnsupportedSchemaVersion:
        pass
    else:
        raise AssertionError("future database schema must be rejected")
    engine.dispose()


def test_v8_oauth_migration_does_not_infer_consent_from_historical_tokens(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'oauth-v8.db'}")
    store.initialize()
    client_id = "mcp_existing_client"
    with store.engine.begin() as connection:
        connection.execute(oauth_clients.insert().values(
            client_id=client_id, redirect_uris=["https://chatgpt.com/connector_platform_oauth_redirect"],
            client_name="Existing ChatGPT connection", created_at=1, expires_at=100,
            persistent=False,
        ))
        connection.execute(oauth_tokens.insert().values(
            token_hash="a" * 64, kind="refresh", client_id=client_id,
            subject="owner", scope="experiments:read offline_access",
            resource="https://gateway.example/mcp", expires_at=50,
            created_at=1, revoked=True, grant_id="b" * 64,
        ))
        connection.exec_driver_sql('ALTER TABLE "gateway_oauth_clients_v1" DROP COLUMN "persistent"')
        connection.execute(schema_version.update().values(version=8))

    assert migrate(store.engine) == SCHEMA_VERSION
    with store.engine.connect() as connection:
        row = connection.execute(select(oauth_clients).where(
            oauth_clients.c.client_id == client_id
        )).mappings().one()
        assert row["persistent"] is False
    store.engine.dispose()


def test_current_schema_revokes_legacy_inferred_client_persistence(tmp_path):
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'oauth-current.db'}",
                        public_url="https://gateway.example")
    store = Store(settings.database_url)
    store.initialize()
    local = Auth(settings, store=store).local
    local.seed_bootstrap("setup-token")
    local.bootstrap_admin("setup-token", "correct horse battery staple")
    session = local.login("correct horse battery staple", "d" * 64)
    client_metadata = {
        "client_name": "Legacy inferred client",
        "redirect_uris": ["https://chatgpt.com/connector_platform_oauth_redirect"],
    }
    client_id = local.register_client(client_metadata)["client_id"]
    migration_now = int(time.time())
    with store.engine.begin() as connection:
        connection.execute(update(oauth_clients).where(
            oauth_clients.c.client_id == client_id
        ).values(expires_at=migration_now + 86400, persistent=True))
        connection.execute(oauth_codes.insert().values(
            code_hash=_sha("legacy-code"), client_id=client_id,
            redirect_uri=client_metadata["redirect_uris"][0],
            scope="experiments:read offline_access", resource=settings.resource,
            code_challenge="a" * 43, subject="owner", expires_at=migration_now + 300,
            created_at=migration_now,
        ))
        connection.execute(oauth_tokens.insert(), [
            {
                "token_hash": _sha("legacy-access"), "kind": "access",
                "client_id": client_id, "subject": "owner",
                "scope": "experiments:read offline_access", "resource": settings.resource,
                "expires_at": migration_now + 3600, "created_at": migration_now,
                "revoked": False, "grant_id": "d" * 64,
            },
            {
                "token_hash": _sha("legacy-refresh"), "kind": "refresh",
                "client_id": client_id, "subject": "owner",
                "scope": "experiments:read offline_access", "resource": settings.resource,
                "expires_at": migration_now + 86400, "created_at": migration_now,
                "revoked": False, "grant_id": "d" * 64,
            },
        ])
        connection.execute(schema_version.update().values(version=12))

    assert migrate(store.engine) == SCHEMA_VERSION
    with store.engine.connect() as connection:
        client = connection.execute(select(
            oauth_clients.c.persistent, oauth_clients.c.expires_at
        ).where(oauth_clients.c.client_id == client_id)).one()
        assert client.persistent is False
        assert client.expires_at <= int(time.time())
        tokens = connection.execute(select(
            oauth_tokens.c.kind, oauth_tokens.c.revoked
        ).where(oauth_tokens.c.client_id == client_id)).all()
        assert sorted(tokens) == [("access", True), ("refresh", True)]
        assert connection.execute(select(oauth_codes.c.code_hash).where(
            oauth_codes.c.client_id == client_id)).first() is None

    with pytest.raises(GatewayError) as expired:
        local._client(client_id)
    assert expired.value.code == "invalid_client"
    assert local.register_client(client_metadata)["client_id"] == client_id
    with pytest.raises(GatewayError) as revoked_refresh:
        local.token({
            "grant_type": "refresh_token", "client_id": client_id,
            "refresh_token": "legacy-refresh", "resource": settings.resource,
        })
    assert revoked_refresh.value.code == "invalid_grant"
    local.authorize({
        "response_type": "code", "client_id": client_id,
        "redirect_uri": client_metadata["redirect_uris"][0],
        "scope": "experiments:read offline_access", "resource": settings.resource,
        "state": "reauthorize", "code_challenge": "a" * 43,
        "code_challenge_method": "S256",
    }, session.token, session.csrf, "approve")
    with store.engine.connect() as connection:
        assert connection.execute(select(oauth_clients.c.persistent).where(
            oauth_clients.c.client_id == client_id)).scalar_one() is True


def test_migration_repairs_provider_tables_missing_from_p1_v10_lineage(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'p1-v10-to-p5.db'}")
    store.initialize()
    with store.engine.begin() as connection:
        connection.execute(oauth_clients.insert().values(
            client_id="mcp_consented_client",
            redirect_uris=["https://chatgpt.com/connector_platform_oauth_redirect"],
            client_name="Explicitly consented P1 client", created_at=1,
            expires_at=2000000000, persistent=True,
        ))
        connection.exec_driver_sql('DROP TABLE "gateway_provider_observations_v1"')
        connection.exec_driver_sql('DROP TABLE "gateway_provider_account_leases_v1"')
        connection.exec_driver_sql('DROP TABLE "gateway_paid_authorizations_v1"')
        connection.exec_driver_sql("DELETE FROM gateway_oauth_login_budget_v1")
        connection.exec_driver_sql(
            "INSERT INTO gateway_oauth_login_budget_v1 VALUES (1, 123456, 1700000000000000)"
        )
        connection.execute(schema_version.update().values(version=10))

    status = migration_status(store.engine)
    assert status["current_version"] == 10
    assert status["planned_versions"] == [11, 12, 13, 14, 15, 16, 17, 18]
    assert migrate(store.engine) == SCHEMA_VERSION
    assert "gateway_provider_observations_v1" in inspect(store.engine).get_table_names()
    assert "gateway_provider_account_leases_v1" in inspect(store.engine).get_table_names()
    assert store.read_provider_observation("runpod") is None
    with store.engine.connect() as connection:
        assert connection.execute(select(oauth_clients.c.persistent).where(
            oauth_clients.c.client_id == "mcp_consented_client")).scalar_one() is True
        assert connection.exec_driver_sql(
            "SELECT tokens_micro, updated_at_us FROM gateway_oauth_login_budget_v1 WHERE id = 1"
        ).one() == (123456, 1700000000000000)
    assert migrate(store.engine) == SCHEMA_VERSION
    store.engine.dispose()


def test_v18_dcr_budget_upgrade_is_additive_and_idempotent(tmp_path):
    from gpu_gateway.local_oauth import oauth_registration_buckets
    store = Store(f"sqlite:///{tmp_path / 'dcr-upgrade.db'}")
    store.initialize()
    with store.engine.begin() as c:
        oauth_registration_buckets.drop(c)
        c.execute(update(schema_version).values(version=17))
        c.execute(oauth_clients.insert().values(
            client_id="before-dcr-limit", redirect_uris=["http://localhost/callback"],
            client_name="Existing", created_at=1, expires_at=2, persistent=True))
    assert migrate(store.engine) == SCHEMA_VERSION
    assert migrate(store.engine) == SCHEMA_VERSION
    with store.engine.connect() as c:
        assert c.execute(select(oauth_registration_buckets)).all() == []
        assert c.execute(select(oauth_clients.c.persistent)).scalar_one() is True
