"""Atomic provider submission-intent and cancel-race contracts."""

from uuid import uuid4

from gpu_gateway.provider_account_challenge import canonical_provider_account_challenge
from gpu_gateway.run_schema import runs
from gpu_gateway.store import Store
from provider_account_lease_test_support import _queued_for_worker


def test_provider_account_reservation_and_submission_intent_commit_together(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'provider-account-intent-atomic.db'}")
    store.initialize()
    run_id, run_token = uuid4().hex, uuid4().hex
    fingerprint = "a" * 64
    challenge = {"name": "gpu-control-" + run_id, "template_id": "template-a"}
    _queued_for_worker(store, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
                       run_lease_token=run_token)

    lease = store.provider_account_leases.reserve_provider_account_lease_with_submission_intent(
        provider="runpod", account_scope="b" * 64, run_id=run_id, owner="owner-a",
        plan_fingerprint=fingerprint, core_plan_fingerprint="c" * 64,
        authorization_id="paid-auth-1", run_lease_token=run_token, attempt=1,
        request_challenge=challenge, now=110,
    )

    assert lease is not None and lease.state == "reserved"
    assert lease.request_challenge == challenge
    job = store.read(run_id)
    assert job["attempt"] == 1
    assert job["submission_intent"] == {
        "provider": "runpod", "owner": "owner-a", "run_id": run_id,
        "attempt": 1, "plan_fingerprint": fingerprint,
        "account_scope": "b" * 64, "core_plan_fingerprint": "c" * 64,
            "authorization_id": "paid-auth-1",
            "provider_challenge_sha256": canonical_provider_account_challenge(challenge)[1],
            "phase": "dispatching", "created_at": 110,
    }
    store.engine.dispose()


def test_non_runpod_submission_intent_is_rejected_after_cancel(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'cancel-before-submit.db'}")
    store.initialize()
    run_id, run_token = uuid4().hex, uuid4().hex
    fingerprint = "a" * 64
    _queued_for_worker(store, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
                       run_lease_token=run_token)
    with store.transaction() as connection:
        connection.execute(runs.update().where(runs.c.id == run_id).values(cancel_requested=True))

    intent = {"provider": "demo", "owner": "owner-a", "run_id": run_id,
              "attempt": 1, "plan_fingerprint": fingerprint,
              "phase": "dispatching", "created_at": 110}
    binding = dict(run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
                   run_lease_token=run_token, attempt=1)
    assert not store.begin_submission(**binding, intent=intent | {"attempt": True})
    assert not store.begin_submission(**binding, intent=intent | {"provider": "demo;other"})
    assert not store.begin_submission(**binding, intent=intent | {"created_at": True})
    assert not store.begin_submission(
        **binding, intent=intent,
    )
    job = store.read(run_id)
    assert job["attempt"] == 0
    assert job["submission_intent"] is None
    store.engine.dispose()


def test_runpod_reservation_is_rejected_after_cancel(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'runpod-cancel-before-submit.db'}")
    store.initialize()
    run_id, run_token = uuid4().hex, uuid4().hex
    fingerprint = "a" * 64
    _queued_for_worker(store, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
                       run_lease_token=run_token)
    with store.transaction() as connection:
        connection.execute(runs.update().where(runs.c.id == run_id).values(cancel_requested=True))

    assert store.provider_account_leases.reserve_provider_account_lease_with_submission_intent(
        provider="runpod", account_scope="b" * 64, run_id=run_id, owner="owner-a",
        plan_fingerprint=fingerprint, core_plan_fingerprint="c" * 64,
        authorization_id="paid-auth-1", run_lease_token=run_token, attempt=1,
        request_challenge={"name": "gpu-control-" + run_id, "template_id": "template-a"}, now=110,
    ) is None
    assert store.read(run_id)["submission_intent"] is None
    store.engine.dispose()


def test_runpod_reserved_lease_is_released_if_cancel_wins_before_dispatch(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'runpod-cancel-after-reserve.db'}")
    store.initialize()
    run_id, run_token = uuid4().hex, uuid4().hex
    fingerprint = "a" * 64
    scope, core_fingerprint = "b" * 64, "c" * 64
    challenge = {"name": "gpu-control-" + run_id, "template_id": "template-a"}
    _queued_for_worker(store, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
                       run_lease_token=run_token)
    lease = store.provider_account_leases.reserve_provider_account_lease_with_submission_intent(
        provider="runpod", account_scope=scope, run_id=run_id, owner="owner-a",
        plan_fingerprint=fingerprint, core_plan_fingerprint=core_fingerprint,
        authorization_id="paid-auth-1", run_lease_token=run_token, attempt=1,
        request_challenge=challenge, now=110,
    )
    assert lease is not None
    with store.transaction() as connection:
        connection.execute(runs.update().where(runs.c.id == run_id).values(cancel_requested=True))

    transition = dict(
        account_scope=scope, run_id=run_id, owner="owner-a",
        plan_fingerprint=fingerprint, lease_token=lease.lease_token,
        run_lease_token=run_token, core_plan_fingerprint=core_fingerprint,
        authorization_id="paid-auth-1", expected_state="reserved",
    )
    assert not store.provider_account_leases.transition_provider_account_lease_for_run(
        **transition, new_state="submitting", now=120,
    )
    assert store.provider_account_leases.transition_provider_account_lease_for_run(
        **transition, new_state="released", now=120,
    )
    current_lease = store.provider_account_leases.read_provider_account_lease_for_run(
        run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        run_lease_token=run_token, now=121,
    )
    assert current_lease is None
    store.engine.dispose()
