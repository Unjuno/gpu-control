"""Lease exclusivity, transitions, and migration contracts."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select

from gpu_gateway.authorization_id import is_authorization_id
from gpu_gateway.provider_account_lease_binding import (
    ProviderLeaseIdentity,
    submission_intent_matches_lease,
)
from gpu_gateway.provider_challenge import bind_provider_challenge
from gpu_gateway.provider_account_lease_store import ProviderAccountLeaseStore
from gpu_gateway.migrations import (
    SCHEMA_VERSION, migration_status, provider_account_leases,
)
from gpu_gateway.store import Store


def test_gateway_authorization_id_grammar_has_one_owner_and_exact_bounds():
    assert all(is_authorization_id(value) for value in (
        "authorization-1", "A_2:approved", "x" * 128,
    ))
    assert all(not is_authorization_id(value) for value in (
        "", "-authorization", "authorization id", "x" * 129,
    ))
    gateway_package = Path(__file__).parents[1] / "gpu_gateway"
    consumers = (
        "paid_authorization_store.py",
        "provider_account_lease_store.py",
        "runpod_account_lease_coordinator.py",
    )
    duplicated_pattern = r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}"
    for filename in consumers:
        source = (gateway_package / filename).read_text(encoding="utf-8")
        assert "is_authorization_id" in source
        assert duplicated_pattern not in source


def test_submission_intent_binding_rejects_identity_and_state_drift():
    identity = ProviderLeaseIdentity(
        provider="runpod", account_scope="a" * 64, run_id="b" * 32,
        owner="owner-a", plan_fingerprint="c" * 64,
        core_plan_fingerprint="d" * 64, authorization_id="auth-1",
    )
    challenge = {"template_id": "template-a", "name": "gpu-control-test"}
    binding = bind_provider_challenge(challenge)
    assert binding is not None
    intent = {
        "provider": identity.provider,
        "account_scope": identity.account_scope,
        "run_id": identity.run_id,
        "owner": identity.owner,
        "plan_fingerprint": identity.plan_fingerprint,
        "core_plan_fingerprint": identity.core_plan_fingerprint,
        "authorization_id": identity.authorization_id,
        "attempt": 1,
        "phase": "dispatching",
        "provider_challenge_sha256": binding.sha256,
    }
    lease = {
        "provider": identity.provider,
        "account_scope": identity.account_scope,
        "run_id": identity.run_id,
        "owner": identity.owner,
        "plan_fingerprint": identity.plan_fingerprint,
        "core_plan_fingerprint": identity.core_plan_fingerprint,
        "authorization_id": identity.authorization_id,
        "request_challenge": binding.payload,
        "request_challenge_sha256": binding.sha256,
        "state": "reserved",
        "lease_token": "e" * 64,
    }
    run = {"attempt": 1}
    common = {
        "run": run,
        "lease": lease,
        "identity": identity,
        "allowed_phases": frozenset({"dispatching"}),
        "allowed_lease_states": frozenset({"reserved"}),
        "lease_token": lease["lease_token"],
    }

    assert submission_intent_matches_lease(intent=intent, **common)
    for field in (
        "provider", "account_scope", "run_id", "owner", "plan_fingerprint",
        "core_plan_fingerprint", "authorization_id", "provider_challenge_sha256",
    ):
        changed = dict(intent)
        changed[field] = "mismatch"
        assert not submission_intent_matches_lease(intent=changed, **common)

    for field in (
        "provider", "account_scope", "run_id", "owner", "plan_fingerprint",
        "core_plan_fingerprint", "authorization_id", "request_challenge_sha256",
        "lease_token",
    ):
        changed = dict(lease)
        changed[field] = "mismatch"
        assert not submission_intent_matches_lease(
            intent=intent, **{**common, "lease": changed},
        )

    assert not submission_intent_matches_lease(
        intent=intent, **{**common, "run": {"attempt": 2}},
    )
    assert not submission_intent_matches_lease(
        intent={**intent, "phase": "unknown"}, **common,
    )
    assert not submission_intent_matches_lease(
        intent=intent, **{**common, "allowed_lease_states": frozenset({"active"})},
    )
    assert not submission_intent_matches_lease(
        intent=intent, **{**common, "lease_token": "f" * 64},
    )


def test_provider_account_lease_excludes_a_second_run_until_confirmed_release(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'provider-account-lease.db'}")
    store.initialize()
    scope = "a" * 64
    plan = "b" * 64
    first_run = uuid4().hex
    second_run = uuid4().hex

    lease = store.provider_account_leases.reserve_provider_account_lease(
        provider="runpod", account_scope=scope, run_id=first_run,
        owner="owner-a", plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", now=100,
    )
    assert lease is not None
    assert lease.state == "reserved"
    assert len(lease.lease_token) == 64
    retry_lease = store.provider_account_leases.reserve_provider_account_lease(
        provider="runpod", account_scope=scope, run_id=first_run,
        owner="owner-a", plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", now=100,
    )
    assert retry_lease is not None
    assert retry_lease.lease_token == lease.lease_token
    assert not store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        expected_state="reserved", new_state="submitting", now=100,
    )
    assert not store.provider_account_leases.bind_provider_account_lease_challenge(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64,
        authorization_id="auth-test", lease_token=lease.lease_token,
        request_challenge={"spec": {"api_key": "must-not-persist"}}, now=100,
    )
    for key_name in ("GPU_CONTROL_COMPLETION_KEY_B64", "adapter_signing_key", "private_key_pem"):
        assert not store.provider_account_leases.bind_provider_account_lease_challenge(
            account_scope=scope, run_id=first_run, owner="owner-a",
            plan_fingerprint=plan, core_plan_fingerprint="e" * 64,
            authorization_id="auth-test", lease_token=lease.lease_token,
            request_challenge={"env": {key_name: "test-placeholder"}}, now=100,
        )
    assert not store.provider_account_leases.bind_provider_account_lease_challenge(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64,
        authorization_id="auth-test", lease_token=lease.lease_token,
        request_challenge={"env": ({"private_key": "test-placeholder"},)}, now=100,
    )
    deeply_nested = {"level": None}
    cursor = deeply_nested
    for _ in range(70):
        cursor["level"] = {"level": None}
        cursor = cursor["level"]
    cursor["completion_key"] = "test-placeholder"
    assert not store.provider_account_leases.bind_provider_account_lease_challenge(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64,
        authorization_id="auth-test", lease_token=lease.lease_token,
        request_challenge=deeply_nested, now=100,
    )
    assert store.provider_account_leases.bind_provider_account_lease_challenge(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64,
        authorization_id="auth-test", lease_token=lease.lease_token,
        request_challenge={"template_id": "gpu-template", "name": "run-" + first_run}, now=100,
    )
    assert store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        expected_state="reserved", new_state="submitting", now=100,
    )
    assert not store.provider_account_leases.bind_provider_account_lease_challenge(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64,
        authorization_id="auth-test", lease_token=lease.lease_token,
        request_challenge={"template_id": "replacement"}, now=100,
    )
    assert not store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=retry_lease.lease_token,
        expected_state="reserved", new_state="submitting", now=100,
    )
    assert store.provider_account_leases.reserve_provider_account_lease(
        provider="runpod", account_scope=scope, run_id=second_run,
        owner="owner-b", plan_fingerprint="c" * 64, core_plan_fingerprint="e" * 64, authorization_id="auth-test", now=101,
    ) is None

    assert store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        expected_state="submitting", new_state="uncertain", now=102,
    )
    assert store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        expected_state="uncertain", new_state="active",
        provider_job_id="pod-1", now=103,
    )
    assert not store.provider_account_leases.release_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        provider_job_id="pod-1", cleanup_confirmed=False, now=104,
    )
    assert store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        expected_state="active", new_state="cleanup_pending", now=105,
    )
    assert not store.provider_account_leases.release_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        provider_job_id="pod-2", cleanup_confirmed=True, now=106,
    )
    assert store.provider_account_leases.release_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        provider_job_id="pod-1", cleanup_confirmed=True, now=107,
    )

    next_lease = store.provider_account_leases.reserve_provider_account_lease(
        provider="runpod", account_scope=scope, run_id=second_run,
        owner="owner-b", plan_fingerprint="c" * 64, core_plan_fingerprint="e" * 64, authorization_id="auth-test", now=108,
    )
    assert next_lease is not None
    assert next_lease.run_id == second_run
    assert next_lease.lease_token != lease.lease_token
    store.engine.dispose()


def test_provider_account_lease_transition_rejects_stale_identity_and_state(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'provider-account-lease-fencing.db'}")
    store.initialize()
    scope = "d" * 64
    run_id = uuid4().hex
    lease = store.provider_account_leases.reserve_provider_account_lease(
        provider="runpod", account_scope=scope, run_id=run_id,
        owner="owner-a", plan_fingerprint="e" * 64, core_plan_fingerprint="e" * 64, authorization_id="auth-test", now=100,
    )
    assert lease is not None
    assert lease.state == "reserved"

    assert not store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=run_id, owner="owner-a",
        plan_fingerprint="f" * 64, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        expected_state="submitting", new_state="active", now=101,
    )
    assert not store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=run_id, owner="owner-a",
        plan_fingerprint="e" * 64, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token="0" * 64,
        expected_state="submitting", new_state="active", now=101,
    )
    assert not store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=run_id, owner="owner-a",
        plan_fingerprint="e" * 64, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        expected_state="active", new_state="cleanup_pending", now=101,
    )
    store.engine.dispose()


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
