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


@pytest.mark.parametrize('failure_code', ['TRAINING_RUNTIME_LIMIT', 'TRAINING_OUTPUT_INVALID',
                                        'TRAINING_METRICS_MISSING', 'TRAINING_PROCESS_SIGNALED'])
def test_failed_checkpoint_requires_confirmed_cleanup_and_owner(failure_code):
    run, fingerprint = "a" * 32, "b" * 64
    checkpoint = {"filename": "checkpoint.pt", "sha256": "c" * 64, "size_bytes": 5}
    result = {"state": "failed", "failure_code": failure_code,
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
        "owner": "owner", "fingerprint": fingerprint, "plan": plan, "state": "cancel_requested",
        "gpu_start_attempted": True, "stage_create_uncertain": True}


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


def test_recovery_continues_after_recoverer_itself_died():
    from custom_training_lifecycle import _recovery_key
    run, fingerprint = 'a' * 32, 'b' * 64
    identity = {'owner': 'owner', 'fingerprint': fingerprint}
    plan = {'run_id': run}
    lock_key = f'custom-training-lock:{run}'
    old = {**identity, 'holder_id': 'fc-old', 'token': '1' * 32}
    recovery_key = _recovery_key(lock_key, old['token'])
    crashed_recovery = {**identity, 'holder_id': 'fc-crashed-recovery', 'token': '2' * 32}
    nested_key = _recovery_key(recovery_key, crashed_recovery['token'])
    crashed_nested = {**identity, 'holder_id': 'fc-crashed-nested', 'token': '3' * 32}
    store = Store({f'custom-training:{run}': {**identity, 'plan': plan, 'state': 'staging',
                                               'handle': 'custom-training-' + run},
                   lock_key: old, recovery_key: crashed_recovery, nested_key: crashed_nested})
    observed = []
    args = {'run_id': run, 'plan_fingerprint': fingerprint, 'approved_plan': plan}
    result = dispatch(store, SimpleNamespace(inspect=lambda *_: {'state': 'running'}), 'owner', 'status', args,
        validate=lambda *_: None, admission_enabled=True, holder_id='fc-new',
        holder_terminal=lambda holder: observed.append(holder) or True)
    assert result == {'state': 'running'}
    assert set(observed) == {'fc-old', 'fc-crashed-recovery', 'fc-crashed-nested'}
    assert not any(key.startswith('custom-training-recovery:') or key == lock_key for key in store)


def test_recovery_never_steals_live_recovery_holder():
    from custom_training_lifecycle import _recovery_key
    run, fingerprint = 'a' * 32, 'b' * 64
    identity = {'owner': 'owner', 'fingerprint': fingerprint}
    lock_key = f'custom-training-lock:{run}'
    old = {**identity, 'holder_id': 'fc-old', 'token': '1' * 32}
    guard_key = _recovery_key(lock_key, old['token'])
    guard = {**identity, 'holder_id': 'fc-live', 'token': '2' * 32}
    store = Store({lock_key: old, guard_key: guard})
    result = dispatch(store, SimpleNamespace(), 'owner', 'status',
        {'run_id': run, 'plan_fingerprint': fingerprint}, validate=lambda *_: None, admission_enabled=True,
        holder_id='fc-new', holder_terminal=lambda holder: holder == 'fc-old')
    assert result == {'state': 'uncertain'}
    assert store[lock_key] == old and store[guard_key] == guard


def test_competing_recoverers_never_overlap_the_run_operation():
    import threading
    class AtomicStore(Store):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.mutex = threading.RLock()
        def put(self, *args, **kwargs):
            with self.mutex:
                return super().put(*args, **kwargs)
        def get(self, *args, **kwargs):
            with self.mutex:
                return super().get(*args, **kwargs)
        def pop(self, *args, **kwargs):
            with self.mutex:
                return super().pop(*args, **kwargs)
    run, fingerprint = 'a' * 32, 'b' * 64
    identity, plan = {'owner': 'owner', 'fingerprint': fingerprint}, {'run_id': run}
    store = AtomicStore({f'custom-training:{run}': {**identity, 'plan': plan, 'state': 'staging',
        'handle': 'custom-training-' + run}, f'custom-training-lock:{run}': {
        **identity, 'holder_id': 'fc-old', 'token': '1' * 32}})
    entered, release = threading.Event(), threading.Event()
    active, maximum, results = [0], [0], []
    def inspect(*_):
        with store.mutex:
            active[0] += 1
            maximum[0] = max(maximum[0], active[0])
        entered.set()
        assert release.wait(5)
        with store.mutex:
            active[0] -= 1
        return {'state': 'running'}
    backend = SimpleNamespace(inspect=inspect)
    args = {'run_id': run, 'plan_fingerprint': fingerprint, 'approved_plan': plan}
    def call(holder):
        results.append(dispatch(store, backend, 'owner', 'status', args,
            validate=lambda *_: None, admission_enabled=True, holder_id=holder,
            holder_terminal=lambda candidate: candidate == 'fc-old'))
    first = threading.Thread(target=call, args=('fc-first',))
    first.start()
    assert entered.wait(5)
    second = threading.Thread(target=call, args=('fc-second',))
    second.start()
    second.join(5)
    assert not second.is_alive()
    assert results == [{'state': 'uncertain'}]
    release.set()
    first.join(5)
    assert not first.is_alive() and maximum == [1]
    assert {'state': 'running'} in results


def test_gpu_start_is_not_repeated_after_one_shot_dict_entry_expires():
    run, fingerprint = 'a' * 32, 'b' * 64
    identity = {'owner': 'owner', 'fingerprint': fingerprint}
    plan = {'run_id': run}
    store = Store({f'custom-training:{run}': {**identity, 'plan': plan, 'state': 'staging',
                                               'handle': 'custom-training-' + run}})
    class Backend:
        def set_gpu_start_claim(self, claim): self.claim = claim
        def set_gpu_start_probe(self, probe): self.probe = probe
        def inspect(self, *_):
            return {'state': 'running' if self.claim() else 'uncertain'}
    backend = Backend()
    args = {'run_id': run, 'plan_fingerprint': fingerprint, 'approved_plan': plan}
    assert dispatch(store, backend, 'owner', 'status', args, validate=lambda *_: None,
        admission_enabled=True)['state'] == 'running'
    assert store[f'custom-training:{run}']['gpu_start_attempted'] is True
    store.pop(f'custom-training-gpu-claim:{run}')  # Modal Dict entries may expire independently.
    assert dispatch(store, backend, 'owner', 'status', args, validate=lambda *_: None,
        admission_enabled=True)['state'] == 'uncertain'
    assert backend.probe() is True


def test_recovered_run_without_journal_never_starts_gpu_again():
    run, fingerprint = 'a' * 32, 'b' * 64
    plan, store = {'run_id': run}, Store()
    class Backend:
        def recover(self, _): return 'custom-training-' + run
        def set_gpu_start_claim(self, claim): self.claim = claim
        def set_gpu_start_probe(self, probe): self.probe = probe
        def inspect(self, *_):
            return {'state': 'running' if self.claim() else 'uncertain'}
    backend = Backend()
    args = {'run_id': run, 'plan_fingerprint': fingerprint, 'approved_plan': plan}
    assert dispatch(store, backend, 'owner', 'status', args, validate=lambda *_: None,
        admission_enabled=True) == {'state': 'uncertain'}
    assert backend.probe() is True


def test_cancel_after_journal_expiry_does_not_claim_cleanup_or_no_gpu():
    run, fingerprint = 'a' * 32, 'b' * 64
    plan, store = {'run_id': run}, Store()
    backend = SimpleNamespace(recover=lambda _: None,
        reconcile_cancelled_stage=lambda _: pytest.fail('previous GPU or stage may have existed'))
    args = {'run_id': run, 'plan_fingerprint': fingerprint, 'approved_plan': plan}
    assert dispatch(store, backend, 'owner', 'cancel', args, validate=lambda *_: None,
                    admission_enabled=True) == {'state': 'cancel_requested'}
    record = store[f'custom-training:{run}']
    assert record['gpu_start_attempted'] is True
    assert record['stage_create_uncertain'] is True


def test_d1_terminal_receipt_reads_checkpoint_after_modal_journal_expiry():
    run, fingerprint = 'a' * 32, 'b' * 64
    commit, image = 'c' * 40, 'im-12345678'
    plan = {'run_id': run, 'commit': commit, 'image_id': image}
    checkpoint = {'filename': 'checkpoint.pt', 'size_bytes': 5, 'sha256': 'd' * 64}
    receipt = {'owner': 'owner', 'run_id': run, 'fingerprint': fingerprint, 'commit': commit,
               'image_id': image, 'state': 'succeeded', 'cleanup': 'confirmed', 'checkpoint': checkpoint}
    backend = SimpleNamespace(checkpoint=lambda *args: {'verified': True},
        recover=lambda *_: pytest.fail('receipt read must not recover or start a job'))
    class ReadOnlyStore(Store):
        def put(self, *_args, **_kwargs): pytest.fail('receipt read must not create journal entries')
    args = {'run_id': run, 'plan_fingerprint': fingerprint, 'approved_plan': plan,
            'approved_result': receipt, 'offset': 0, 'max_bytes': 5}
    assert dispatch(ReadOnlyStore(), backend, 'owner', 'checkpoint', args, validate=lambda *_: None,
        admission_enabled=False) == {'state': 'succeeded', 'checkpoint_chunk': {'verified': True}}
    for change in ({'owner': 'other'}, {'fingerprint': 'e' * 64}, {'commit': 'e' * 40},
                   {'image_id': 'im-other'}, {'cleanup': 'unknown'}, {'state': 'failed'}):
        with pytest.raises(ValueError, match='invalid_terminal_receipt'):
            dispatch(ReadOnlyStore(), backend, 'owner', 'checkpoint',
                {**args, 'approved_result': {**receipt, **change}}, validate=lambda *_: None, admission_enabled=False)


@pytest.mark.parametrize('failure_code', ['TRAINING_OUTPUT_INVALID', 'TRAINING_METRICS_MISSING',
                                        'TRAINING_PROCESS_SIGNALED'])
def test_failed_d1_receipt_remains_owner_and_plan_bound(failure_code):
    run, fingerprint = 'a' * 32, 'b' * 64
    plan = {'run_id': run, 'commit': 'c' * 40, 'image_id': 'im-12345678'}
    checkpoint = {'filename': 'checkpoint.pt', 'size_bytes': 5, 'sha256': 'd' * 64}
    receipt = {'owner': 'owner', 'run_id': run, 'fingerprint': fingerprint, 'commit': plan['commit'],
               'image_id': plan['image_id'], 'state': 'failed', 'cleanup': 'confirmed',
               'failure_code': failure_code, 'checkpoint': checkpoint}
    backend = SimpleNamespace(checkpoint=lambda *_: {'verified': True})
    args = {'run_id': run, 'plan_fingerprint': fingerprint, 'approved_plan': plan,
            'approved_result': receipt, 'offset': 0, 'max_bytes': 5}
    assert dispatch(Store(), backend, 'owner', 'checkpoint', args, validate=lambda *_: None,
                    admission_enabled=False)['state'] == 'succeeded'
    for change in ({'owner': 'other'}, {'fingerprint': 'e' * 64}, {'commit': 'e' * 40},
                   {'cleanup': 'unknown'}, {'failure_code': 'UNREVIEWED_FAILURE'},
                   {'checkpoint': {**checkpoint, 'sha256': 'bad'}}):
        with pytest.raises(ValueError, match='invalid_terminal_receipt'):
            dispatch(Store(), backend, 'owner', 'checkpoint', {**args, 'approved_result': {**receipt, **change}},
                     validate=lambda *_: None, admission_enabled=False)


def test_gpu_start_flag_survives_immediate_terminal_observation():
    run, fingerprint = 'a' * 32, 'b' * 64
    identity, plan = {'owner': 'owner', 'fingerprint': fingerprint}, {'run_id': run}
    store = Store({f'custom-training:{run}': {**identity, 'plan': plan, 'state': 'staging',
        'handle': 'custom-training-' + run}})
    class Backend:
        def set_gpu_start_claim(self, claim): self.claim = claim
        def inspect(self, *_):
            assert self.claim() is True
            return {'state': 'succeeded', 'cleanup': 'confirmed'}
    result = dispatch(store, Backend(), 'owner', 'status',
        {'run_id': run, 'plan_fingerprint': fingerprint, 'approved_plan': plan},
        validate=lambda *_: None, admission_enabled=True)
    assert result['state'] == 'succeeded'
    assert store[f'custom-training:{run}']['gpu_start_attempted'] is True


def test_github_installation_jwt_passes_lifecycle_and_stage_once():
    from custom_training_sandbox import create_training_stage_sandbox
    run, fingerprint = "a" * 32, "b" * 64
    plan = {"run_id": run, "repository": "owner/project", "commit": "c" * 40}
    token = "ghs_123_" + "a" * 160 + "." + "b" * 160 + "." + "c" * 70
    calls = []
    def start(value, source_token=None):
        create_training_stage_sandbox(value, app=None, image=None, source_volume=None, checkpoint_volume=None,
            source_token=source_token, create=lambda *args, **kwargs: calls.append(kwargs))
        return "custom-training-" + run
    args = {"run_id": run, "plan_fingerprint": fingerprint, "plan": plan, "approved_plan": plan,
            "source_token": token, "authorization_expires_at": int(time.time()) + 60}
    store = Store()
    result = dispatch(store, SimpleNamespace(start=start), "owner", "submit", args,
                      validate=lambda *_: None, admission_enabled=True)
    assert result == {"state": "staging"} and len(calls) == 1
    assert token not in repr(store)
    assert calls[0]["env"]["GPU_CONTROL_SOURCE_TOKEN"] == token


def test_invalid_source_token_is_rejected_before_claim_or_provider_call():
    run, fingerprint = "a" * 32, "b" * 64
    plan = {"run_id": run}
    store = Store()
    args = {"run_id": run, "plan_fingerprint": fingerprint, "plan": plan, "approved_plan": plan,
            "source_token": "x" * 30 + "\r\ninvalid", "authorization_expires_at": int(time.time()) + 60}
    response = dispatch(store, SimpleNamespace(start=lambda *_args, **_kwargs: pytest.fail("must not start")),
                        "owner", "submit", args, validate=lambda *_: None, admission_enabled=True)
    assert response == {"state": "blocked", "reason": "TRAINING_SOURCE_TOKEN_INVALID"}
    assert f"custom-training:{run}" not in store


def test_invalid_token_does_not_reject_an_existing_uncertain_dispatch():
    run, fingerprint = "a" * 32, "b" * 64
    plan = {"run_id": run}
    store = Store({f"custom-training:{run}": {"owner": "owner", "fingerprint": fingerprint,
        "plan": plan, "state": "dispatching"}})
    args = {"run_id": run, "plan_fingerprint": fingerprint, "plan": plan, "approved_plan": plan,
            "source_token": "x" * 30 + "\ninvalid", "authorization_expires_at": int(time.time()) + 60}
    result = dispatch(store, SimpleNamespace(start=lambda *_args, **_kwargs: pytest.fail("must not restart")),
                      "owner", "submit", args, validate=lambda *_: None, admission_enabled=True)
    assert result == {"state": "uncertain"}
    assert store[f"custom-training:{run}"]["state"] == "dispatching"


def test_invalid_token_during_an_active_claim_does_not_release_it():
    run, fingerprint = "a" * 32, "b" * 64
    plan = {"run_id": run}
    lock = {"owner": "owner", "fingerprint": fingerprint, "holder_id": "fc-previous", "token": "c" * 32}
    store = Store({f"custom-training-lock:{run}": lock})
    args = {"run_id": run, "plan_fingerprint": fingerprint, "plan": plan, "approved_plan": plan,
            "source_token": "x" * 30 + "\ninvalid", "authorization_expires_at": int(time.time()) + 60}
    result = dispatch(store, SimpleNamespace(start=lambda *_a, **_k: pytest.fail("must not start")),
                      "owner", "submit", args, validate=lambda *_: None, admission_enabled=True,
                      holder_id="fc-current", holder_terminal=lambda _: False)
    assert result == {"state": "uncertain"}
    assert store[f"custom-training-lock:{run}"] == lock


def test_cancelled_uncertain_stage_can_attest_no_gpu_claim_only_under_lock():
    run, fp = "a99f535884854069b39b332e32290c0b", "4bdf46d267e062c8020da4dccb048de9b0c30fc98a1d864ea9f4a63beeca10a4"
    identity = {"owner": "owner", "fingerprint": fp}
    plan = {"run_id": run, "execution_kind": "owner_selected_python"}
    base = {**identity, "plan": plan, "state": "cancel_requested", "stage_create_uncertain": True}
    args = {"run_id": run, "plan_fingerprint": fp, "approved_plan": plan}
    backend = SimpleNamespace(recover=lambda _: None, cancel=lambda _: {"state": "uncertain"},
                              reconcile_cancelled_stage=lambda _: {"state": "uncertain"})
    def call(store):
        return dispatch(store, backend, "owner", "cancel", args, validate=lambda *_: None,
                        admission_enabled=True, holder_id="fc-12345678", holder_terminal=lambda _: False,
                        legacy_worker_proof=lambda *_: True)
    store = Store({f"custom-training:{run}": base, f"custom-training-cancel:{run}": identity})
    proof = call(store)["cancelled_stage_proof"]
    assert proof["kind"] == "cancelled_stage_no_gpu_v1" and proof["run_id"] == run
    assert proof["plan_fingerprint"] == fp and type(proof["observed_at"]) is int
    assert store[f"custom-training:{run}"] == base
    for update in ({"gpu_start_attempted": True}, {"handle": "custom-training-" + run},
                   {"stage_create_uncertain": False}):
        s = Store({f"custom-training:{run}": {**base, **update}, f"custom-training-cancel:{run}": identity})
        result = call(s)
        assert "cancelled_stage_proof" not in result
    s = Store({f"custom-training:{run}": base, f"custom-training-cancel:{run}": identity,
               f"custom-training-gpu-claim:{run}": identity})
    assert "cancelled_stage_proof" not in call(s)
    s = Store({f"custom-training:{run}": base, f"custom-training-cancel:{run}": identity,
               f"custom-training-lock:{run}": {**identity, "holder_id": "fc-other", "token": "c" * 32}})
    assert "cancelled_stage_proof" not in call(s)
    s = Store({f"custom-training:{run}": base, f"custom-training-cancel:{run}": identity})
    without_historical_result = dispatch(s, backend, "owner", "cancel", args, validate=lambda *_: None,
        admission_enabled=True, holder_id="fc-12345678", legacy_worker_proof=lambda *_: False)
    assert "cancelled_stage_proof" not in without_historical_result


@pytest.mark.parametrize("keep_record,keep_intent", [(False, False), (True, False), (False, True), (True, True)])
def test_durable_site_cancel_cannot_restart_gpu_after_provider_keys_expire(keep_record, keep_intent):
    run, fp = "a" * 32, "b" * 64
    identity = {"owner": "owner", "fingerprint": fp}
    plan = {"run_id": run, "execution_kind": "owner_selected_python"}
    record = {**identity, "plan": plan, "state": "cancel_requested", "stage_create_uncertain": True}
    values = {}
    if keep_record: values[f"custom-training:{run}"] = record
    if keep_intent: values[f"custom-training-cancel:{run}"] = identity
    store = Store(values)
    backend = SimpleNamespace(recover=lambda _: None, start=lambda *_a, **_k: pytest.fail("must not start"))
    args = {"run_id": run, "plan_fingerprint": fp, "approved_plan": plan}
    result = dispatch(store, backend, "owner", "cancel", args, validate=lambda *_: None,
                      admission_enabled=True, holder_id="fc-12345678")
    assert result["state"] == "cancel_requested"
    assert store[f"custom-training:{run}"]["state"] == "cancel_requested"
    assert store[f"custom-training-cancel:{run}"] == identity
    assert f"custom-training-gpu-claim:{run}" not in store
    if not keep_record:
        assert store[f"custom-training:{run}"]["gpu_start_attempted"] is True


def test_reviewed_ambiguous_run_gpu_claim_is_permanently_fenced():
    run = "a99f535884854069b39b332e32290c0b"
    fp = "4bdf46d267e062c8020da4dccb048de9b0c30fc98a1d864ea9f4a63beeca10a4"
    plan = {"run_id": run, "execution_kind": "owner_selected_python"}
    store = Store({f"custom-training:{run}": {"owner": "owner", "fingerprint": fp,
        "plan": plan, "state": "staging", "handle": "custom-training-" + run}})
    class Backend:
        def set_gpu_start_claim(self, callback): self.claim = callback
        def inspect(self, *_):
            assert self.claim() is False
            return {"state": "uncertain"}
    result = dispatch(store, Backend(), "owner", "status", {"run_id": run, "plan_fingerprint": fp,
        "approved_plan": plan}, validate=lambda *_: None, admission_enabled=True)
    assert result == {"state": "uncertain"}
    assert f"custom-training-gpu-claim:{run}" not in store


def test_reviewed_fence_prevents_real_backend_gpu_create_after_staging(monkeypatch, tmp_path):
    from custom_training_backend import CustomTrainingBackend
    run = "a99f535884854069b39b332e32290c0b"
    fp = "4bdf46d267e062c8020da4dccb048de9b0c30fc98a1d864ea9f4a63beeca10a4"
    plan = {"run_id": run, "execution_kind": "owner_selected_python", "commit": "c" * 40,
      "command": ["python", "train.py"], "runtime_seconds": 120, "gpu": "T4",
      "manifest_sha256": "d" * 64, "lock_sha256": "e" * 64, "dependencies_lock": "requirements.lock",
      "manifest": {"python_version": "3.12"}}
    handle = "custom-training-" + run
    store = Store({f"custom-training:{run}": {"owner": "owner", "fingerprint": fp,
        "plan": plan, "state": "staging", "handle": handle}})
    backend = CustomTrainingBackend(app=None, image=None, source_volume=None, checkpoint_volume=None,
        create=lambda *_a, **_k: pytest.fail("must not create GPU"), lookup=lambda _: None, stage=None,
        source_root=str(tmp_path))
    monkeypatch.setattr(backend, "_finish_stage", lambda *_a, **_k: True)
    monkeypatch.setattr(backend, "_valid_stage_binding", lambda *_: True)
    monkeypatch.setattr(backend, "_stage_checkpoint_visible", lambda *_: True)
    stage = SimpleNamespace(poll=lambda: 0)
    monkeypatch.setattr(backend, "inspect", lambda *_: backend._start_gpu_from_stage(stage, plan, handle))
    result = dispatch(store, backend, "owner", "status", {"run_id": run, "plan_fingerprint": fp,
        "approved_plan": plan}, validate=lambda *_: None, admission_enabled=True)
    assert result == {"state": "uncertain"}
    assert f"custom-training-gpu-claim:{run}" not in store
