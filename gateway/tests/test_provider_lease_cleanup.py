"""Atomic provider lease cleanup and terminal-run contracts."""

from uuid import uuid4

from sqlalchemy import select

from gpu_gateway.migrations import provider_account_leases
from gpu_gateway.run_schema import control, runs
from gpu_gateway.store import Store
from provider_account_lease_test_support import _queued_for_worker


def test_provider_cleanup_release_and_terminal_run_commit_atomically(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'provider-account-cleanup-atomic.db'}")
    store.initialize()
    run_id, run_token = uuid4().hex, uuid4().hex
    scope, fingerprint = "b" * 64, "a" * 64
    challenge = {"template_id": "template-a", "name": "gpu-control-" + run_id}
    _queued_for_worker(store, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
                       run_lease_token=run_token)
    lease = store.provider_account_leases.reserve_provider_account_lease_with_submission_intent(
        provider="runpod", account_scope=scope, run_id=run_id, owner="owner-a",
        plan_fingerprint=fingerprint, core_plan_fingerprint="c" * 64,
        authorization_id="paid-auth-1", run_lease_token=run_token,
        attempt=1, request_challenge=challenge, now=110,
    )
    assert lease is not None
    assert store.provider_account_leases.transition_provider_account_lease_for_run(
        account_scope=scope, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        lease_token=lease.lease_token, run_lease_token=run_token,
        core_plan_fingerprint="c" * 64, authorization_id="paid-auth-1",
        expected_state="reserved", new_state="submitting", now=115,
    )
    assert store.provider_account_leases.transition_provider_account_lease_for_run(
        account_scope=scope, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        lease_token=lease.lease_token, run_lease_token=run_token,
        core_plan_fingerprint="c" * 64, authorization_id="paid-auth-1",
        expected_state="submitting", new_state="active", provider_job_id="pod-1", now=120,
    )
    with store.transaction() as connection:
        intent = store.read(run_id)["submission_intent"] | {"phase": "handle_persisted"}
        connection.execute(runs.update().where(runs.c.id == run_id).values(
            state="running", handle={"pod_id": "pod-1"}, submission_intent=intent,
            slot_reserved=True, cleanup_state="pending",
            result={"schema_version": 2, "cleanup_state": "pending", "checks": []},
        ))
        connection.execute(control.update().where(control.c.id == 1).values(active_count=1))
    assert store.provider_account_leases.transition_provider_account_lease_for_run(
        account_scope=scope, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        lease_token=lease.lease_token, run_lease_token=run_token,
        core_plan_fingerprint="c" * 64, authorization_id="paid-auth-1",
        expected_state="active", new_state="cleanup_pending", now=125,
    )
    result = {"schema_version": 2, "cleanup_state": "complete", "checks": []}

    assert not store.provider_account_leases.finish_run_after_provider_cleanup(
        account_scope=scope, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        lease_token=lease.lease_token, run_lease_token=run_token,
        core_plan_fingerprint="c" * 64, authorization_id="paid-auth-1",
        provider_job_id="pod-wrong", cleanup_confirmed=True,
        state="succeeded", result=result, error="", record_version=2, now=130,
    )
    assert not store.provider_account_leases.finish_run_after_provider_cleanup(
        account_scope=scope, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        lease_token=lease.lease_token, run_lease_token=run_token,
        core_plan_fingerprint="c" * 64, authorization_id="paid-auth-1",
        provider_job_id="pod-1", cleanup_confirmed=False,
        state="succeeded", result=result, error="", record_version=2, now=130,
    )
    assert store.provider_account_leases.finish_run_after_provider_cleanup(
        account_scope=scope, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        lease_token=lease.lease_token, run_lease_token=run_token,
        core_plan_fingerprint="c" * 64, authorization_id="paid-auth-1",
        provider_job_id="pod-1", cleanup_confirmed=True,
        state="succeeded", result=result, error="", record_version=2, now=130,
    )
    saved = store.read(run_id)
    assert saved["state"] == "succeeded"
    assert saved["cleanup_state"] == "complete"
    assert saved["slot_reserved"] is False
    assert saved["result"]["cleanup_state"] == "complete"
    with store.engine.connect() as connection:
        lease_state = connection.execute(select(provider_account_leases.c.state)).scalar_one()
        active_count = connection.execute(select(control.c.active_count)).scalar_one()
    assert lease_state == "released"
    assert active_count == 0
    store.engine.dispose()


def test_pre_submission_abort_releases_lease_slot_and_run_claim_atomically(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'provider-account-pre-submit-abort.db'}")
    store.initialize()
    run_id, run_token = uuid4().hex, uuid4().hex
    scope, fingerprint = "d" * 64, "e" * 64
    challenge = {"template_id": "template-a", "name": "gpu-control-" + run_id}
    _queued_for_worker(store, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
                       run_lease_token=run_token)
    lease = store.provider_account_leases.reserve_provider_account_lease_with_submission_intent(
        provider="runpod", account_scope=scope, run_id=run_id, owner="owner-a",
        plan_fingerprint=fingerprint, core_plan_fingerprint="f" * 64,
        authorization_id="paid-auth-2", run_lease_token=run_token,
        attempt=1, request_challenge=challenge, now=110,
    )
    assert lease is not None
    with store.transaction() as connection:
        connection.execute(runs.update().where(runs.c.id == run_id).values(
            state="submitting", slot_reserved=True, cancel_requested=True,
        ))
        connection.execute(control.update().where(control.c.id == 1).values(active_count=1))
    result = {"schema_version": 2, "cleanup_state": "not_required", "checks": []}
    kwargs = dict(
        account_scope=scope, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        lease_token=lease.lease_token, run_lease_token=run_token,
        core_plan_fingerprint="f" * 64, authorization_id="paid-auth-2",
        state="cancelled", result=result, error="cancelled_before_submit",
        record_version=2, now=120,
    )
    assert store.provider_account_leases.finish_run_after_pre_submission_abort(**kwargs)
    assert not store.provider_account_leases.finish_run_after_pre_submission_abort(**kwargs)
    saved = store.read(run_id)
    assert saved["state"] == "cancelled"
    assert saved["slot_reserved"] is False
    assert saved["lease_token"] == ""
    with store.engine.connect() as connection:
        assert connection.execute(select(provider_account_leases.c.state)).scalar_one() == "released"
        assert connection.execute(select(control.c.active_count)).scalar_one() == 0
    store.engine.dispose()
