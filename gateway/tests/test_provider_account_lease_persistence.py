"""Provider account lease persistence, migration, and concurrency contracts."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from gpu_gateway.migrations import SCHEMA_VERSION, migration_status
from gpu_gateway.provider_account_lease_store import ProviderAccountLeaseStore
from gpu_gateway.store import Store



def test_provider_account_lease_schema_migrates_additively(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'provider-account-lease-migration.db'}")
    store.initialize()

    status = migration_status(store.engine)

    assert SCHEMA_VERSION == 17
    assert status["current_version"] == SCHEMA_VERSION
    assert status["migration_required"] is False
    with store.engine.connect() as connection:
        assert connection.exec_driver_sql(
            "SELECT count(*) FROM gateway_provider_account_leases_v1"
        ).scalar_one() == 0
        assert {column["name"] for column in __import__("sqlalchemy").inspect(connection).get_columns(
            "gateway_provider_account_leases_v1"
        )} >= {"core_plan_fingerprint", "authorization_id", "request_challenge",
              "request_challenge_sha256"}
    store.engine.dispose()


def test_provider_account_lease_v10_upgrades_without_losing_held_lease(tmp_path):
    from sqlalchemy import create_engine
    from gpu_gateway.migrations import migrate

    engine = create_engine(f"sqlite:///{tmp_path / 'provider-account-v10.db'}")
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE gateway_schema_version (id INTEGER PRIMARY KEY, version INTEGER NOT NULL)"
        )
        connection.exec_driver_sql("INSERT INTO gateway_schema_version VALUES (1, 10)")
        connection.exec_driver_sql("""
            CREATE TABLE gateway_provider_account_leases_v1 (
                account_scope VARCHAR(64) PRIMARY KEY, provider VARCHAR(32) NOT NULL,
                run_id VARCHAR(40) NOT NULL UNIQUE, owner VARCHAR(128) NOT NULL,
                plan_fingerprint VARCHAR(64) NOT NULL, state VARCHAR(24) NOT NULL,
                lease_token VARCHAR(64) NOT NULL, provider_job_id VARCHAR(512),
                updated_at INTEGER NOT NULL
            )
        """)
        connection.exec_driver_sql("""
            INSERT INTO gateway_provider_account_leases_v1
            VALUES ('aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',
                    'runpod', 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb', 'owner-a',
                    'cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc',
                    'uncertain', 'dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd',
                    NULL, 123)
        """)

    assert migrate(engine) == SCHEMA_VERSION
    with engine.connect() as connection:
        row = connection.exec_driver_sql(
            "SELECT state, run_id, updated_at, core_plan_fingerprint, authorization_id "
            "FROM gateway_provider_account_leases_v1"
        ).one()
        assert tuple(row) == ("uncertain", "b" * 32, 123, None, None)
    engine.dispose()


def test_provider_account_lease_serializes_independent_store_instances(tmp_path):
    database = tmp_path / "provider-account-lease-shared.db"
    stores = [Store(f"sqlite:///{database}") for _ in range(2)]
    for store in stores:
        store.initialize()
    scope = "f" * 64

    def reserve(index):
        return stores[index].provider_account_leases.reserve_provider_account_lease(
            provider="runpod", account_scope=scope, run_id=uuid4().hex,
            owner=f"owner-{index}", plan_fingerprint=str(index) * 64, core_plan_fingerprint="e" * 64, authorization_id="auth-test", now=200 + index,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(reserve, (0, 1)))

    assert sum(result is not None for result in results) == 1
    for store in stores:
        store.engine.dispose()


def test_provider_account_lease_rejects_mismatched_identity_after_insert_conflict(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'provider-account-lease-conflict.db'}")
    store.initialize()
    scope = "9" * 64
    run_id = uuid4().hex
    # Simulate another transaction winning the unique account-scope insert
    # after this reservation's initial empty read. PostgreSQL can reach this
    # naturally; the SQLite trigger makes the conflict path deterministic.
    with store.engine.begin() as connection:
        connection.exec_driver_sql(f"""
            CREATE TRIGGER competing_provider_lease
            BEFORE INSERT ON gateway_provider_account_leases_v1
            WHEN NEW.account_scope = '{scope}'
            BEGIN
                INSERT INTO gateway_provider_account_leases_v1
                (account_scope, provider, run_id, owner, plan_fingerprint, state,
                 lease_token, provider_job_id, updated_at)
                VALUES ('{scope}', 'runpod', '{run_id}', 'owner-a', '{'a' * 64}',
                        'submitting', '{'1' * 64}', NULL, 100);
                SELECT RAISE(IGNORE);
            END;
        """)

    lease = store.provider_account_leases.reserve_provider_account_lease(
        provider="runpod", account_scope=scope, run_id=run_id,
        owner="owner-a", plan_fingerprint="b" * 64, core_plan_fingerprint="e" * 64, authorization_id="auth-test", now=101,
    )

    assert lease is None
    store.engine.dispose()


def test_provider_account_lease_persistence_has_one_dedicated_owner(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'provider-lease-owner.db'}")
    assert isinstance(store.provider_account_leases, ProviderAccountLeaseStore)
    for legacy_method in (
            "reserve_provider_account_lease",
            "bind_provider_account_lease_challenge",
            "reserve_provider_account_lease_with_submission_intent",
            "read_provider_account_lease_for_run",
            "transition_provider_account_lease",
            "transition_provider_account_lease_for_run",
            "finish_run_after_provider_cleanup",
            "finish_run_after_pre_submission_abort",
            "release_provider_account_lease"):
        assert not hasattr(store, legacy_method)
    store.engine.dispose()
