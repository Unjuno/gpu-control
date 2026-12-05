"""Read-only Gateway database migration preflight contracts."""

from sqlalchemy import create_engine, inspect, select, text, update

from gpu_gateway.migrations import SCHEMA_VERSION, migration_status, schema_version
from gpu_gateway.store import Store
from migration_test_support import _legacy_v1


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
