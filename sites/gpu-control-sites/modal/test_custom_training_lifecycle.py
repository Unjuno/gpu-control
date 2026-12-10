import time
from types import SimpleNamespace

import pytest

from custom_training_lifecycle import dispatch
from custom_training_tool_args import lifecycle_arguments


class Store(dict):
    def put(self, key, value, *, skip_if_exists=False):
        if skip_if_exists and key in self:
            return False
        self[key] = value
        return True


def test_timeout_checkpoint_requires_confirmed_cleanup_and_owner():
    run, fingerprint = "a" * 32, "b" * 64
    checkpoint = {"filename": "checkpoint.pt", "sha256": "c" * 64, "size_bytes": 5}
    result = {"state": "failed", "failure_code": "TRAINING_RUNTIME_LIMIT",
              "cleanup": "confirmed", "checkpoint": checkpoint}
    store = Store({f"custom-training:{run}": {"owner": "owner", "fingerprint": fingerprint,
        "state": "failed", "plan": {"run_id": run}, "handle": "custom-training-" + run, "terminal": result}})
    backend = SimpleNamespace(checkpoint=lambda run_id, metadata, offset, size: {"verified": True})
    args = {"run_id": run, "plan_fingerprint": fingerprint, "offset": 0, "max_bytes": 5}
    response = dispatch(store, backend, "owner", "checkpoint", args, validate=lambda *_: None, admission_enabled=False)
    assert response == {"state": "succeeded", "checkpoint_chunk": {"verified": True}}
    with pytest.raises(ValueError, match="run_identity_mismatch"):
        dispatch(store, backend, "other", "checkpoint", args, validate=lambda *_: None, admission_enabled=False)
    result["cleanup"] = "pending"
    assert dispatch(store, backend, "owner", "checkpoint", args, validate=lambda *_: None,
                    admission_enabled=False) == {"state": "checkpoint_not_ready"}


def test_one_start_bound_to_owner_and_cancel_until_terminal():
    run = "a" * 32
    plan = {"run_id": run}
    args = {"run_id": run, "plan_fingerprint": "b" * 64, "plan": plan,
            "approved_plan": plan, "authorization_expires_at": int(time.time()) + 60}
    starts, cancels = [], []
    states = iter([{"state": "running"}, {"state": "cancelled", "cleanup": "confirmed"}])
    backend = SimpleNamespace(start=lambda plan, source_token=None: starts.append((plan, source_token)) or f"custom-training-{run}",
                              cancel=lambda handle: cancels.append(handle),
                              inspect=lambda *_: next(states))
    store = Store()
    def call(action, owner="owner"):
        bound = {**args, "approved_plan": plan}
        return dispatch(store, backend, owner, action, bound, validate=lambda *_: None, admission_enabled=True)
    assert call("submit") == {"state": "staging"}
    assert call("submit") == {"state": "staging"}
    with pytest.raises(ValueError, match="run_identity_mismatch"):
        call("status", "other")
    assert call("cancel") == {"state": "cancel_requested"}
    assert call("cancel") == {"state": "cancelled", "cleanup": "confirmed"}
    assert call("status") == {"state": "cancelled", "cleanup": "confirmed"}
    assert call("status") == {"state": "cancelled", "cleanup": "confirmed"}
    assert len(starts) == 1 and starts[0][1] is None and cancels == [f"custom-training-{run}"] * 2


def test_ambiguous_start_never_retries():
    run = "a" * 32
    plan = {"run_id": run}
    args = {"run_id": run, "plan_fingerprint": "b" * 64, "plan": plan,
            "approved_plan": plan, "authorization_expires_at": int(time.time()) + 60}
    attempts = []
    def start(_, source_token=None):
        attempts.append(1)
        raise TimeoutError()
    store = Store()
    backend = SimpleNamespace(start=start)
    with pytest.raises(TimeoutError):
        dispatch(store, backend, "owner", "submit", args, validate=lambda *_: None, admission_enabled=True)
    assert dispatch(store, backend, "owner", "submit", args, validate=lambda *_: None,
                    admission_enabled=True) == {"state": "uncertain"}
    assert attempts == [1]


def test_closed_admission_and_invalid_plan_never_claim_or_start():
    run = "a" * 32
    plan = {"run_id": run}
    args = {"run_id": run, "plan_fingerprint": "b" * 64, "plan": plan,
            "approved_plan": plan, "authorization_expires_at": int(time.time()) + 60}
    store = Store()
    backend = SimpleNamespace(start=lambda _: pytest.fail("must not start"))
    assert dispatch(store, backend, "owner", "submit", args, validate=lambda *_: None,
                    admission_enabled=False)["state"] == "blocked"
    def reject(*_):
        raise ValueError("invalid_budget")
    with pytest.raises(ValueError, match="invalid_budget"):
        dispatch(store, backend, "owner", "submit", args, validate=reject, admission_enabled=True)
    assert not store


def test_cleanup_must_be_confirmed_before_success_or_checkpoint():
    run = "a" * 32
    fingerprint = "b" * 64
    plan = {"run_id": run}
    args = {"run_id": run, "plan_fingerprint": fingerprint, "plan": plan,
            "approved_plan": plan, "authorization_expires_at": int(time.time()) + 60}
    backend = SimpleNamespace(start=lambda _, source_token=None: f"custom-training-{run}", cancel=lambda _: None,
        inspect=lambda *_: {"state": "succeeded", "cleanup": "pending"},
        checkpoint=lambda *_: pytest.fail("must not read before cleanup"))
    store = Store()
    dispatch(store, backend, "owner", "submit", args, validate=lambda *_: None, admission_enabled=True)
    status_args = {"run_id": run, "plan_fingerprint": fingerprint}
    assert dispatch(store, backend, "owner", "status", status_args,
                    validate=lambda *_: None, admission_enabled=True) == {
                        "state": "cleanup_pending", "execution_state": "succeeded"}


def test_declared_artifact_reads_require_success_and_confirmed_cleanup():
    run = "a" * 32
    fingerprint = "b" * 64
    plan = {"run_id": run}
    args = {"run_id": run, "plan_fingerprint": fingerprint, "plan": plan,
            "approved_plan": plan, "authorization_expires_at": int(time.time()) + 60}
    artifact_id = "c" * 64
    artifact = {"artifact_id": artifact_id, "path": "artifacts/result.csv",
                "size_bytes": 4, "sha256": "d" * 64}
    backend = SimpleNamespace(start=lambda *_args, **_kwargs: f"custom-training-{run}",
        cancel=lambda *_: None,
        inspect=lambda *_: {"state": "succeeded", "cleanup": "confirmed", "artifacts": [artifact]},
        artifact=lambda _run, _manifest, offset, maximum: {"offset": offset, "max_bytes": maximum})
    store = Store()
    dispatch(store, backend, "owner", "submit", args, validate=lambda *_: None, admission_enabled=True)
    assert dispatch(store, backend, "owner", "status", {
        "run_id": run, "plan_fingerprint": fingerprint, "approved_plan": plan},
        validate=lambda *_: None, admission_enabled=True)["state"] == "succeeded"
    result = dispatch(store, backend, "owner", "artifact", {
        "run_id": run, "plan_fingerprint": fingerprint, "artifact_id": artifact_id,
        "offset": 0, "max_bytes": 100}, validate=lambda *_: None, admission_enabled=True)
    assert result == {"state": "succeeded", "artifact_chunk": {"offset": 0, "max_bytes": 100}}
    with pytest.raises(ValueError, match="run_identity_mismatch"):
        dispatch(store, backend, "other-owner", "artifact", {
            "run_id": run, "plan_fingerprint": fingerprint, "artifact_id": artifact_id,
            "offset": 0, "max_bytes": 100}, validate=lambda *_: None, admission_enabled=True)


def test_cancel_during_cpu_staging_finishes_without_gpu_start():
    run = "a" * 32
    fingerprint = "b" * 64
    plan = {"run_id": run}
    args = {"run_id": run, "plan_fingerprint": fingerprint, "plan": plan,
            "approved_plan": plan, "authorization_expires_at": int(time.time()) + 60}
    starts, inspections, cancellations = [], [], []
    store = Store()

    def cancel(handle):
        assert store[f"custom-training:{run}"]["state"] == "cancel_requested"
        cancellations.append(handle)
        if len(cancellations) == 1:
            return {"state": "uncertain"}
        return {"state": "cancelled", "cleanup": "confirmed", "gpu_used": False}

    backend = SimpleNamespace(
        start=lambda *_args, **_kwargs: starts.append("stage") or f"custom-training-{run}",
        cancel=cancel,
        inspect=lambda *_args: inspections.append("inspect") or pytest.fail("cancel already completed"),
    )
    assert dispatch(store, backend, "owner", "submit", args, validate=lambda *_: None,
                    admission_enabled=True) == {"state": "staging"}
    status_args = {"run_id": run, "plan_fingerprint": fingerprint}
    assert dispatch(store, backend, "owner", "cancel", status_args, validate=lambda *_: None,
                    admission_enabled=True) == {"state": "cancel_requested"}
    assert dispatch(store, backend, "owner", "status", status_args, validate=lambda *_: None,
                    admission_enabled=True) == {
                        "state": "cancelled", "cleanup": "confirmed", "gpu_used": False}
    assert starts == ["stage"] and inspections == []
    assert cancellations == [f"custom-training-{run}"] * 2


def test_adapter_argument_projection_preserves_checkpoint_and_artifact_chunks():
    common = {"run_id": "a" * 32, "plan_fingerprint": "b" * 64, "approved_plan": {"run_id": "a" * 32},
              "offset": 128, "max_bytes": 4096}
    checkpoint = lifecycle_arguments("training_checkpoint", common)
    assert checkpoint == common
    artifact_args = {**common, "artifact_id": "c" * 64}
    assert lifecycle_arguments("training_artifact", artifact_args) == artifact_args
    assert lifecycle_arguments("training_status", common) == {
        "run_id": common["run_id"], "plan_fingerprint": common["plan_fingerprint"],
        "approved_plan": common["approved_plan"]}


def test_missing_journal_recovers_only_the_same_plan_without_starting_again():
    run = "a" * 32
    fingerprint = "b" * 64
    plan = {"run_id": run, "commit": "c" * 40}
    starts, inspections = [], []
    backend = SimpleNamespace(
        recover=lambda candidate: f"custom-training-{run}" if candidate == plan else None,
        start=lambda *_args, **_kwargs: starts.append("start") or pytest.fail("must not start"),
        inspect=lambda handle, candidate, cancelled: inspections.append((handle, candidate, cancelled)) or
            {"state": "succeeded", "cleanup": "confirmed", "gpu_used": True},
    )
    store = Store()
    result = dispatch(store, backend, "owner", "status", {
        "run_id": run, "plan_fingerprint": fingerprint, "approved_plan": plan,
    }, validate=lambda *_: None, admission_enabled=False)
    assert result["state"] == "succeeded"
    assert inspections == [(f"custom-training-{run}", plan, False)]
    assert starts == []
    assert store[f"custom-training:{run}"]["owner"] == "owner"


def test_missing_journal_without_recovery_evidence_is_uncertain_and_never_allocates():
    run = "a" * 32
    plan = {"run_id": run}
    starts = []
    backend = SimpleNamespace(recover=lambda _plan: None,
        start=lambda *_args, **_kwargs: starts.append(1))
    result = dispatch(Store(), backend, "owner", "status", {
        "run_id": run, "plan_fingerprint": "b" * 64, "approved_plan": plan,
    }, validate=lambda *_: None, admission_enabled=True)
    assert result == {"state": "uncertain"}
    assert starts == []


def test_uncertain_provider_observation_is_returned_without_caching_terminal_state():
    run = "a" * 32
    fingerprint = "b" * 64
    plan = {"run_id": run}
    args = {"run_id": run, "plan_fingerprint": fingerprint, "plan": plan,
            "approved_plan": plan, "authorization_expires_at": int(time.time()) + 60}
    states = iter([{"state": "uncertain", "cleanup": "unknown"},
                   {"state": "failed", "cleanup": "confirmed", "failure_code": "PROVIDER_FAILED"}])
    backend = SimpleNamespace(start=lambda *_args, **_kwargs: f"custom-training-{run}",
        cancel=lambda *_: None, inspect=lambda *_: next(states))
    store = Store()
    dispatch(store, backend, "owner", "submit", args, validate=lambda *_: None, admission_enabled=True)

    observed = dispatch(store, backend, "owner", "status", {
        "run_id": run, "plan_fingerprint": fingerprint}, validate=lambda *_: None, admission_enabled=True)
    assert observed == {"state": "uncertain", "cleanup": "unknown"}
    assert store[f"custom-training:{run}"]["state"] == "staging"
    assert "terminal" not in store[f"custom-training:{run}"]

    terminal = dispatch(store, backend, "owner", "status", {
        "run_id": run, "plan_fingerprint": fingerprint}, validate=lambda *_: None, admission_enabled=True)
    assert terminal == {"state": "failed", "cleanup": "confirmed", "failure_code": "PROVIDER_FAILED"}
    assert store[f"custom-training:{run}"]["terminal"] == terminal


def test_cancel_retries_missing_stage_cleanup_without_inspecting_or_starting_gpu():
    run = "a" * 32
    fingerprint = "b" * 64
    plan = {"run_id": run}
    args = {"run_id": run, "plan_fingerprint": fingerprint, "plan": plan,
            "approved_plan": plan, "authorization_expires_at": int(time.time()) + 60}
    events = []
    cleanup_states = iter([{"state": "uncertain"}, {"state": "uncertain"},
                           {"state": "uncertain"},
                           {"state": "cancelled", "cleanup": "confirmed", "gpu_used": False}])
    backend = SimpleNamespace(
        start=lambda *_args, **_kwargs: f"custom-training-{run}",
        cancel=lambda _handle: next(cleanup_states),
        reconcile_cancelled_stage=lambda run_id: events.append(("reconcile", run_id)) or next(cleanup_states),
        inspect=lambda *_args: pytest.fail("cancelled run must never advance or inspect for GPU start"))
    store = Store()
    assert dispatch(store, backend, "owner", "submit", args, validate=lambda *_: None,
                    admission_enabled=True) == {"state": "staging"}
    status_args = {"run_id": run, "plan_fingerprint": fingerprint}
    assert dispatch(store, backend, "owner", "cancel", status_args, validate=lambda *_: None,
                    admission_enabled=True) == {"state": "cancel_requested"}
    assert dispatch(store, backend, "owner", "status", status_args, validate=lambda *_: None,
                    admission_enabled=True) == {
                        "state": "cancelled", "cleanup": "confirmed", "gpu_used": False}
    assert events == [("reconcile", run), ("reconcile", run)]


def test_cancel_intent_is_persisted_before_handle_recovery_and_survives_lost_create_response():
    run = "a" * 32
    fingerprint = "b" * 64
    plan = {"run_id": run}
    store = Store({f"custom-training:{run}": {
        "owner": "owner", "fingerprint": fingerprint, "plan": plan, "state": "dispatching"}})
    recoveries, cancellations = [], []

    def recover(candidate):
        assert store[f"custom-training:{run}"]["state"] == "cancel_requested"
        recoveries.append(candidate)
        return None if len(recoveries) == 1 else f"custom-training-{run}"

    backend = SimpleNamespace(recover=recover,
        start=lambda *_args, **_kwargs: pytest.fail("must not retry ambiguous create"),
        cancel=lambda handle: cancellations.append(handle) or {
            "state": "cancelled", "cleanup": "confirmed", "gpu_used": False},
        inspect=lambda *_args: pytest.fail("cancelled recovery must never inspect or advance to GPU"))
    cancel_args = {"run_id": run, "plan_fingerprint": fingerprint, "approved_plan": plan}
    assert dispatch(store, backend, "owner", "cancel", cancel_args,
                    validate=lambda *_: None, admission_enabled=True) == {"state": "cancel_requested"}
    assert store[f"custom-training:{run}"]["state"] == "cancel_requested"
    assert dispatch(store, backend, "owner", "status", cancel_args,
                    validate=lambda *_: None, admission_enabled=True) == {
                        "state": "cancelled", "cleanup": "confirmed", "gpu_used": False}
    assert recoveries == [plan, plan]
    assert cancellations == [f"custom-training-{run}"]


def test_cancel_without_journal_persists_intent_even_when_provider_handle_is_not_visible():
    run = "a" * 32
    fingerprint = "b" * 64
    plan = {"run_id": run}
    store = Store()
    backend = SimpleNamespace(recover=lambda _plan: None,
        start=lambda *_args, **_kwargs: pytest.fail("must not allocate"))
    args = {"run_id": run, "plan_fingerprint": fingerprint, "approved_plan": plan}
    assert dispatch(store, backend, "owner", "cancel", args,
                    validate=lambda *_: None, admission_enabled=True) == {"state": "cancel_requested"}
    assert store[f"custom-training:{run}"] == {
        "owner": "owner", "fingerprint": fingerprint, "plan": plan, "state": "cancel_requested"}


def test_lost_stage_without_recoverable_handle_reconciles_cleanup_until_confirmed():
    run = "c" * 32
    fingerprint = "d" * 64
    plan = {"run_id": run}
    store = Store({f"custom-training:{run}": {
        "owner": "owner", "fingerprint": fingerprint, "plan": plan, "state": "cancel_requested"}})
    recoveries, reconciliations = [], []
    cleanup = iter([{"state": "uncertain"},
                    {"state": "cancelled", "cleanup": "confirmed", "gpu_used": False}])
    backend = SimpleNamespace(
        recover=lambda _plan: recoveries.append("recover") or None,
        reconcile_cancelled_stage=lambda run_id: reconciliations.append(run_id) or next(cleanup),
        start=lambda *_args, **_kwargs: pytest.fail("must not allocate"),
    )
    args = {"run_id": run, "plan_fingerprint": fingerprint, "approved_plan": plan}
    assert dispatch(store, backend, "owner", "status", args,
                    validate=lambda *_: None, admission_enabled=True) == {"state": "cancel_requested"}
    assert dispatch(store, backend, "owner", "status", args,
                    validate=lambda *_: None, admission_enabled=True) == {
                        "state": "cancelled", "cleanup": "confirmed", "gpu_used": False}
    assert recoveries == ["recover", "recover"]
    assert reconciliations == [run, run]
    assert store[f"custom-training:{run}"]["terminal"]["cleanup"] == "confirmed"


def test_cancel_racing_with_status_cannot_confirm_before_inflight_create_finishes():
    import threading
    run, fingerprint = 'a' * 32, 'b' * 64
    key = f'custom-training:{run}'
    plan = {'run_id': run}
    store = Store({key: {'owner': 'owner', 'fingerprint': fingerprint, 'plan': plan,
                         'handle': 'custom-training-' + run, 'state': 'staging'}})
    entered, release = threading.Event(), threading.Event()
    events, results = [], []

    def inspect(*_args):
        entered.set()
        assert release.wait(5)
        events.append('gpu_create_finished')
        return {'state': 'running'}

    def cancel(_handle):
        events.append('gpu_stopped')
        return {'state': 'cancelled', 'cleanup': 'confirmed'}

    backend = SimpleNamespace(inspect=inspect, cancel=cancel)
    args = {'run_id': run, 'plan_fingerprint': fingerprint, 'approved_plan': plan}
    worker = threading.Thread(target=lambda: results.append(dispatch(store, backend, 'owner', 'status', args,
                                                                      validate=lambda *_: None,
                                                                      admission_enabled=True)))
    worker.start()
    assert entered.wait(5)
    pending = dispatch(store, backend, 'owner', 'cancel', args, validate=lambda *_: None, admission_enabled=True)
    assert pending == {'state': 'cancel_requested'}
    assert events == []
    assert store[f'custom-training-cancel:{run}'] == {'owner': 'owner', 'fingerprint': fingerprint}
    release.set()
    worker.join(5)
    assert not worker.is_alive()
    assert events == ['gpu_create_finished', 'gpu_stopped']
    assert results == [{'state': 'cancelled', 'cleanup': 'confirmed'}]
    assert store[key]['terminal']['cleanup'] == 'confirmed'


def test_interrupted_run_lock_never_expires_into_a_second_operation():
    run, fingerprint = 'a' * 32, 'b' * 64
    plan = {'run_id': run}
    identity = {'owner': 'owner', 'fingerprint': fingerprint}
    store = Store({f'custom-training:{run}': {**identity, 'plan': plan, 'state': 'staging',
                                               'handle': 'custom-training-' + run},
                   f'custom-training-lock:{run}': identity})
    backend = SimpleNamespace(inspect=lambda *_: pytest.fail('locked operation must not start'),
                              cancel=lambda *_: pytest.fail('locked operation must not cancel'))
    args = {'run_id': run, 'plan_fingerprint': fingerprint, 'approved_plan': plan}
    assert dispatch(store, backend, 'owner', 'cancel', args, validate=lambda *_: None,
                    admission_enabled=True) == {'state': 'cancel_requested'}
    assert dispatch(store, backend, 'owner', 'status', args, validate=lambda *_: None,
                    admission_enabled=True) == {'state': 'uncertain'}
    assert store[f'custom-training-cancel:{run}'] == identity


def test_cancel_during_submit_is_processed_before_submit_returns():
    import threading
    run, fingerprint = 'a' * 32, 'b' * 64
    plan = {'run_id': run}
    args = {'run_id': run, 'plan_fingerprint': fingerprint, 'plan': plan,
            'approved_plan': plan, 'authorization_expires_at': int(time.time()) + 60}
    store, events, results = Store(), [], []
    entered, release = threading.Event(), threading.Event()
    def start(_plan, source_token=None):
        entered.set()
        assert release.wait(5)
        events.append('stage_created')
        return 'custom-training-' + run
    def cancel(_handle):
        events.append('stage_stopped')
        return {'state': 'cancelled', 'cleanup': 'confirmed', 'gpu_used': False}
    backend = SimpleNamespace(start=start, cancel=cancel)
    worker = threading.Thread(target=lambda: results.append(dispatch(store, backend, 'owner', 'submit', args,
                                                                      validate=lambda *_: None,
                                                                      admission_enabled=True)))
    worker.start()
    assert entered.wait(5)
    assert dispatch(store, backend, 'owner', 'cancel', args, validate=lambda *_: None,
                    admission_enabled=True) == {'state': 'cancel_requested'}
    release.set()
    worker.join(5)
    assert not worker.is_alive()
    assert events == ['stage_created', 'stage_stopped']
    assert results == [{'state': 'cancelled', 'cleanup': 'confirmed', 'gpu_used': False}]


def test_stale_lock_only_recovered_after_holder_terminal_proof():
    run, fingerprint = 'a' * 32, 'b' * 64
    identity = {'owner': 'owner', 'fingerprint': fingerprint}
    plan = {'run_id': run}
    old_lock = {**identity, 'holder_id': 'fc-old', 'token': 'c' * 32}
    store = Store({f'custom-training:{run}': {**identity, 'plan': plan, 'state': 'staging',
                                               'handle': 'custom-training-' + run},
                   f'custom-training-lock:{run}': old_lock})
    backend = SimpleNamespace(inspect=lambda *_: {'state': 'running'})
    args = {'run_id': run, 'plan_fingerprint': fingerprint, 'approved_plan': plan}
    for proof in (lambda _: False, lambda _: None):
        assert dispatch(store, backend, 'owner', 'status', args, validate=lambda *_: None,
                        admission_enabled=True, holder_id='fc-new', holder_terminal=proof) == {'state': 'uncertain'}
        assert store[f'custom-training-lock:{run}'] == old_lock
    assert dispatch(store, backend, 'owner', 'status', args, validate=lambda *_: None,
                    admission_enabled=True, holder_id='fc-new', holder_terminal=lambda _: True) == {'state': 'running'}
    assert f'custom-training-lock:{run}' not in store


def test_recovery_never_removes_a_replacement_lock():
    run, fingerprint = 'a' * 32, 'b' * 64
    identity = {'owner': 'owner', 'fingerprint': fingerprint}
    old = {**identity, 'holder_id': 'fc-old', 'token': 'c' * 32}
    replacement = {**identity, 'holder_id': 'fc-other', 'token': 'd' * 32}
    store = Store({f'custom-training-lock:{run}': old})
    def terminal(_):
        store[f'custom-training-lock:{run}'] = replacement
        return True
    args = {'run_id': run, 'plan_fingerprint': fingerprint}
    assert dispatch(store, SimpleNamespace(), 'owner', 'status', args, validate=lambda *_: None,
                    admission_enabled=True, holder_id='fc-new', holder_terminal=terminal) == {'state': 'uncertain'}
    assert store[f'custom-training-lock:{run}'] == replacement


def test_ambiguous_stage_creation_cannot_confirm_cancel_without_handle():
    run, fingerprint = 'a' * 32, 'b' * 64
    plan = {'run_id': run}
    store = Store({f'custom-training:{run}': {'owner': 'owner', 'fingerprint': fingerprint,
                                               'plan': plan, 'state': 'dispatching'}})
    backend = SimpleNamespace(recover=lambda _: None,
                              reconcile_cancelled_stage=lambda _: pytest.fail('stage may still appear'))
    args = {'run_id': run, 'plan_fingerprint': fingerprint, 'approved_plan': plan}
    assert dispatch(store, backend, 'owner', 'cancel', args, validate=lambda *_: None,
                    admission_enabled=True) == {'state': 'cancel_requested'}
    assert store[f'custom-training:{run}']['stage_create_uncertain'] is True


def test_terminal_checkpoint_read_does_not_spawn_or_acquire_a_run_lock():
    run, fingerprint = 'a' * 32, 'b' * 64
    checkpoint = {'filename': 'checkpoint.pt', 'sha256': 'c' * 64, 'size_bytes': 5}
    class ReadOnlyStore(Store):
        def put(self, *args, **kwargs):
            pytest.fail('terminal artifact reads must not mutate the run store')
    store = ReadOnlyStore({f'custom-training:{run}': {'owner': 'owner', 'fingerprint': fingerprint,
        'state': 'succeeded', 'plan': {'run_id': run}, 'handle': 'custom-training-' + run,
        'terminal': {'state': 'succeeded', 'cleanup': 'confirmed', 'checkpoint': checkpoint}}})
    backend = SimpleNamespace(checkpoint=lambda *_: {'verified': True})
    assert dispatch(store, backend, 'owner', 'checkpoint', {'run_id': run, 'plan_fingerprint': fingerprint,
        'offset': 0, 'max_bytes': 5}, validate=lambda *_: None, admission_enabled=False) == {
            'state': 'succeeded', 'checkpoint_chunk': {'verified': True}}
