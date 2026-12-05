"""PostgreSQL runtime-role Store paths, grouped by behavior."""

import os
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from uuid import uuid4

import pytest
from sqlalchemy import insert, select, text, update
from sqlalchemy.exc import DBAPIError

from gpu_gateway.config import Settings
from gpu_gateway.migrations import paid_authorizations, provider_account_leases, provider_observations
from gpu_gateway.provider_evidence import _canonical
from gpu_gateway.run_schema import control, runs
from gpu_gateway.store import Store
from gpu_gateway.worker import Worker
from database_runtime_roles_test_support import DEPLOY, _store_transactions_as_role


@pytest.fixture(scope="module")
def runtime_role_store():
    """Initialize the disposable database and runtime ACLs once."""
    url = os.environ.get("GATEWAY_TEST_DATABASE_URL")
    if not url:
        pytest.skip("requires the dedicated disposable PostgreSQL test database")
    store = Store(url)
    assert store.engine.dialect.name == "postgresql"
    with store.engine.connect() as connection:
        if not connection.execute(text("SELECT current_setting('is_superuser') = 'on'")).scalar_one():
            store.engine.dispose()
            pytest.skip("runtime Store role regression requires the disposable PostgreSQL superuser")
    store.initialize()
    with store.engine.begin() as connection:
        connection.exec_driver_sql((DEPLOY / "database-runtime-roles-bootstrap.sql").read_text().replace("%", "%%"))
        connection.exec_driver_sql((DEPLOY / "database-runtime-roles-ownership.sql").read_text().replace("%", "%%"))
        connection.exec_driver_sql("SET ROLE gpu_control_migrate")
        connection.exec_driver_sql((DEPLOY / "database-runtime-roles.sql").read_text().replace("%", "%%"))
    try:
        yield store
    finally:
        store.engine.dispose()


def _seed_run(store, *, run_id, token, owner, fingerprint, state, cancel=False,
             approval_id="", approved_until=0, plan=None, attempt=0,
             submission_intent=None, handle=None, slot_reserved=False,
             cleanup_state="unknown", result=None):
    with store.engine.begin() as connection:
        connection.execute(insert(runs).values(
            id=run_id, owner=owner, idempotency_key="role-api-" + run_id,
            request_hash="1" * 64, fingerprint=fingerprint,
            plan=plan or {"schema_version": 2}, state=state,
            created_at=100, started_at=100, approved_until=approved_until,
            approval_id=approval_id, handle=handle, result=result, error="",
            lease_until=1000, lease_token=token, cancel_requested=cancel,
            slot_reserved=slot_reserved, record_version=2,
            cleanup_state=cleanup_state, finished_at=None,
            result_manifest=None, admission=None, attempt=attempt,
            submission_intent=submission_intent, last_observed_at=None,
        ))


def test_worker_cpu_terminal_completion_releases_slot_under_runtime_role(runtime_role_store):
    store = runtime_role_store
    # Ordinary CPU/demo terminal completion must not write the protected slot
    # or counter columns directly from the worker role.
    cpu_run, cpu_token = uuid4().hex, uuid4().hex
    _seed_run(store, run_id=cpu_run, token=cpu_token, owner="role-cpu-" + cpu_run,
             fingerprint="1" * 64, state="running", slot_reserved=True)
    with store.engine.begin() as connection:
        connection.execute(update(control).where(control.c.id == 1).values(
            active_count=control.c.active_count + 1))
    worker = Worker(store, Settings(), {}, clock=lambda: 200)
    with _store_transactions_as_role(store, "gpu_control_worker"):
        worker.finish({"id": cpu_run, "lease_token": cpu_token, "plan": {},
                       "fingerprint": "1" * 64}, "failed", error="role-test")
    assert store.read(cpu_run)["slot_reserved"] is False
    with store.engine.connect() as connection:
        assert connection.execute(select(control.c.active_count)).scalar_one() == 0


def test_provider_cleanup_is_identity_bound_idempotent_and_releases_account_lease(runtime_role_store):
    store = runtime_role_store
    # Provider cleanup: wrong provider identity leaves all state intact; valid
    # completion releases the account lease and slot once, through the helper.
    cleanup_run, cleanup_token = uuid4().hex, uuid4().hex
    owner, fingerprint, scope = "role-cleanup-" + cleanup_run, "2" * 64, "3" * 64
    core_fingerprint, authorization_id = "4" * 64, "role-paid-cleanup"
    challenge = {"template_id": "template-role", "name": "role-" + cleanup_run}
    _seed_run(store, run_id=cleanup_run, token=cleanup_token, owner=owner,
             fingerprint=fingerprint, state="submitting")
    lease = store.provider_account_leases.reserve_provider_account_lease_with_submission_intent(
        provider="runpod", account_scope=scope, run_id=cleanup_run, owner=owner,
        plan_fingerprint=fingerprint, core_plan_fingerprint=core_fingerprint,
        authorization_id=authorization_id, run_lease_token=cleanup_token,
        attempt=1, request_challenge=challenge, now=110)
    assert lease is not None
    assert store.provider_account_leases.transition_provider_account_lease_for_run(
        account_scope=scope, run_id=cleanup_run, owner=owner,
        plan_fingerprint=fingerprint, lease_token=lease.lease_token,
        run_lease_token=cleanup_token, core_plan_fingerprint=core_fingerprint,
        authorization_id=authorization_id, expected_state="reserved",
        new_state="submitting", now=111)
    assert store.provider_account_leases.transition_provider_account_lease_for_run(
        account_scope=scope, run_id=cleanup_run, owner=owner,
        plan_fingerprint=fingerprint, lease_token=lease.lease_token,
        run_lease_token=cleanup_token, core_plan_fingerprint=core_fingerprint,
        authorization_id=authorization_id, expected_state="submitting",
        new_state="active", provider_job_id="role-pod", now=112)
    with store.engine.begin() as connection:
        run = connection.execute(select(runs).where(runs.c.id == cleanup_run)).mappings().one()
        connection.execute(update(runs).where(runs.c.id == cleanup_run).values(
            state="running", handle={"pod_id": "role-pod"}, slot_reserved=True,
            cleanup_state="pending", result={"schema_version": 2, "cleanup_state": "pending"},
            submission_intent=run["submission_intent"] | {"phase": "handle_persisted"},
        ))
        connection.execute(update(control).where(control.c.id == 1).values(
            active_count=control.c.active_count + 1))
    assert store.provider_account_leases.transition_provider_account_lease_for_run(
        account_scope=scope, run_id=cleanup_run, owner=owner,
        plan_fingerprint=fingerprint, lease_token=lease.lease_token,
        run_lease_token=cleanup_token, core_plan_fingerprint=core_fingerprint,
        authorization_id=authorization_id, expected_state="active",
        new_state="cleanup_pending", now=113)
    cleanup_kwargs = dict(
        account_scope=scope, run_id=cleanup_run, owner=owner,
        plan_fingerprint=fingerprint, lease_token=lease.lease_token,
        run_lease_token=cleanup_token, core_plan_fingerprint=core_fingerprint,
        authorization_id=authorization_id, provider_job_id="role-pod",
        cleanup_confirmed=True, state="succeeded",
        result={"schema_version": 2, "cleanup_state": "complete", "checks": []},
        error="", record_version=2, now=120,
    )
    with _store_transactions_as_role(store, "gpu_control_worker"):
        assert store.provider_account_leases.finish_run_after_provider_cleanup(
            **(cleanup_kwargs | {"provider_job_id": "wrong-pod"})) is False
        assert store.provider_account_leases.finish_run_after_provider_cleanup(**cleanup_kwargs) is True
        assert store.provider_account_leases.finish_run_after_provider_cleanup(**cleanup_kwargs) is False
    assert store.read(cleanup_run)["slot_reserved"] is False
    with store.engine.connect() as connection:
        assert connection.execute(select(provider_account_leases.c.state).where(
            provider_account_leases.c.account_scope == scope)).scalar_one() == "released"
        assert connection.execute(select(control.c.active_count)).scalar_one() == 0


def test_pre_submission_abort_releases_provider_lease_and_slot(runtime_role_store):
    store = runtime_role_store
    # Proven pre-submission abort uses the same role-limited slot release.
    abort_run, abort_token = uuid4().hex, uuid4().hex
    abort_owner, abort_fingerprint, abort_scope = "role-abort-" + abort_run, "5" * 64, "6" * 64
    abort_auth, abort_core = "role-paid-abort", "7" * 64
    _seed_run(store, run_id=abort_run, token=abort_token, owner=abort_owner,
             fingerprint=abort_fingerprint, state="submitting")
    abort_lease = store.provider_account_leases.reserve_provider_account_lease_with_submission_intent(
        provider="runpod", account_scope=abort_scope, run_id=abort_run, owner=abort_owner,
        plan_fingerprint=abort_fingerprint, core_plan_fingerprint=abort_core,
        authorization_id=abort_auth, run_lease_token=abort_token,
        attempt=1, request_challenge={"template_id": "template-role", "name": "abort-" + abort_run},
        now=130)
    assert abort_lease is not None
    with store.engine.begin() as connection:
        connection.execute(update(runs).where(runs.c.id == abort_run).values(
            cancel_requested=True, slot_reserved=True))
        connection.execute(update(control).where(control.c.id == 1).values(
            active_count=control.c.active_count + 1))
    abort_kwargs = dict(
        account_scope=abort_scope, run_id=abort_run, owner=abort_owner,
        plan_fingerprint=abort_fingerprint, lease_token=abort_lease.lease_token,
        run_lease_token=abort_token, core_plan_fingerprint=abort_core,
        authorization_id=abort_auth, state="cancelled",
        result={"schema_version": 2, "cleanup_state": "not_required", "checks": []},
        error="cancelled_before_submit", record_version=2, now=140,
    )
    with _store_transactions_as_role(store, "gpu_control_worker"):
        assert store.provider_account_leases.finish_run_after_pre_submission_abort(**abort_kwargs) is True
        assert store.provider_account_leases.finish_run_after_pre_submission_abort(**abort_kwargs) is False
    assert store.read(abort_run)["slot_reserved"] is False
    with store.engine.connect() as connection:
        assert connection.execute(select(provider_account_leases.c.state).where(
            provider_account_leases.c.account_scope == abort_scope)).scalar_one() == "released"
        assert connection.execute(select(control.c.active_count)).scalar_one() == 0


def test_api_observation_lock_serializes_worker_publication(runtime_role_store):
    store = runtime_role_store
    # API locks signed observation rows through the definer function. A second
    # publisher remains blocked until the API's transaction ends.
    observation = {"provider": "runpod", "version": 1,
                   "observed_at": 100, "expires_at": 300, "payload": {}}
    with store.engine.begin() as connection:
        connection.execute(insert(provider_observations).values(
            provider="runpod", version=1, observed_at=100, expires_at=300,
            envelope=observation,
            envelope_sha256=sha256(_canonical(observation)).hexdigest()))
    newer_observation = {"provider": "runpod", "version": 2,
                         "observed_at": 200, "expires_at": 400, "payload": {}}

    def publish_as_worker_with_timeout():
        with store.engine.connect() as writer:
            transaction = writer.begin()
            try:
                writer.exec_driver_sql("SET LOCAL ROLE gpu_control_worker")
                writer.exec_driver_sql("SET LOCAL lock_timeout = '300ms'")
                writer.execute(update(provider_observations).where(
                    provider_observations.c.provider == "runpod").values(
                        version=2, observed_at=200, expires_at=400,
                        envelope=newer_observation,
                        envelope_sha256=sha256(_canonical(newer_observation)).hexdigest()))
                transaction.rollback()
                return None
            except DBAPIError as exc:
                state = getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)
                transaction.rollback()
                return state

    with ThreadPoolExecutor(max_workers=1) as pool:
        with _store_transactions_as_role(store, "gpu_control_api"):
            with store.transaction() as connection:
                assert store.provider_observations.read(
                    "runpod", connection=connection, lock=True) is not None
                future = pool.submit(publish_as_worker_with_timeout)
                assert future.result(timeout=5) == "55P03"
        with store.engine.begin() as writer:
            writer.exec_driver_sql("SET LOCAL ROLE gpu_control_worker")
            writer.execute(update(provider_observations).where(
                provider_observations.c.provider == "runpod").values(
                    version=2, observed_at=200, expires_at=400,
                    envelope=newer_observation,
                    envelope_sha256=sha256(_canonical(newer_observation)).hexdigest()))


def test_worker_reads_paid_authorization_with_select_only_role(runtime_role_store):
    store = runtime_role_store
    # The worker's paid-authorization reader locks the run for serialization,
    # but reads the authorization row with SELECT-only privileges.
    auth_run, auth_token = uuid4().hex, uuid4().hex
    auth_owner, auth_fingerprint, approval_id = "role-auth-" + uuid4().hex, "9" * 64, uuid4().hex
    envelope = {"authorization_id": "paid-role-1", "issuer": "issuer-role",
                "run_id": auth_run, "owner": auth_owner,
                "gateway_plan_fingerprint": auth_fingerprint, "expires_at": 500}
    encoded = __import__("json").dumps(envelope, ensure_ascii=True, sort_keys=True,
                                        separators=(",", ":"), allow_nan=False).encode("ascii")
    _seed_run(store, run_id=auth_run, token=auth_token, owner=auth_owner,
             fingerprint=auth_fingerprint, state="approved", approval_id=approval_id,
             approved_until=450, plan={"schema_version": 2})
    with store.engine.begin() as connection:
        connection.execute(insert(paid_authorizations).values(
            run_id=auth_run, owner=auth_owner, plan_fingerprint=auth_fingerprint,
            approval_id=approval_id, authorization_id="paid-role-1", issuer="issuer-role",
            envelope=envelope, envelope_sha256=sha256(encoded).hexdigest(), created_at=100))
    with _store_transactions_as_role(store, "gpu_control_worker"):
        assert store.paid_authorization_store.read_current(
            run_id=auth_run, owner=auth_owner, plan_fingerprint=auth_fingerprint,
            approval_id=approval_id, now=200) is not None
