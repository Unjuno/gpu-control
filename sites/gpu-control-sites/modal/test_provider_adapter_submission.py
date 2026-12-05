import pytest

from provider_adapter_contract import AdapterError
from provider_adapter_submission import (
    ProviderSubmissionLifecycle,
    SAFE_PROVIDER_FAILURE_CODES,
    queued_response,
    submission_owner_binding,
)


OWNER = "owner@example.test"
NOW = 1_800_000_000
RUN = {
    "id": "a" * 32,
    "fingerprint": "b" * 64,
    "plan": {"provider": "modal_gpu"},
}
ARGUMENTS = {"run_id": RUN["id"]}
HANDLE = {
    "provider": "modal_gpu", "run_id": RUN["id"],
    "plan_fingerprint": RUN["fingerprint"], "transport": "modal_spawn_v1",
}


def test_queued_lifecycle_envelope_uses_shared_schema_version():
    result = queued_response(RUN)
    assert result["schema_version"] == 2


class Store(dict):
    def put(self, key, value, *, skip_if_exists=False):
        if skip_if_exists and key in self:
            return False
        self[key] = value
        return True


class Worker:
    def __init__(self, *, error=None):
        self.calls = []
        self.error = error

    def spawn(self, owner, arguments):
        self.calls.append((owner, arguments))
        if self.error:
            raise self.error


class Volume:
    def __init__(self):
        self.commits = 0

    def commit(self):
        self.commits += 1


class Service:
    def __init__(self, *, submit_error=None, recovered=None):
        self.submit_error = submit_error
        self.recovered = recovered
        self.observations = []

    def validate_submission(self, owner, arguments):
        return RUN

    def submit_validated(self, run):
        if self.submit_error:
            raise self.submit_error
        return {"status": "accepted", "machine_state": {"provider_handle": {"provider": "modal_gpu"}}}

    def reconcile_submission(self, run):
        return self.recovered

    def observe(self, tool, arguments):
        self.observations.append((tool, arguments))
        return {"status": "succeeded"}


def make_lifecycle(*, store=None, worker=None, service=None, clock=None):
    store = store if store is not None else Store()
    worker = worker if worker is not None else Worker()
    service = service if service is not None else Service()
    volume = Volume()
    lifecycle = ProviderSubmissionLifecycle(
        store, lambda: service, worker, volume, clock=clock or (lambda: NOW),
    )
    return lifecycle, store, worker, service, volume


def test_submit_claims_once_and_returns_stable_queued_contract():
    lifecycle, store, worker, _service, _volume = make_lifecycle()

    result = lifecycle.submit(OWNER, ARGUMENTS)

    assert result["status"] == "pending"
    assert result["machine_state"]["provider_handle"] == HANDLE
    assert store[RUN["id"]]["state"] == "claimed"
    assert store[RUN["id"]]["owner_binding_sha256"] == submission_owner_binding(OWNER)
    assert worker.calls == [(OWNER, ARGUMENTS)]


@pytest.mark.parametrize("tool", ["experiment_status", "experiment_cancel"])
def test_observe_projects_internal_claim_to_public_queued_state(tool):
    store = Store({RUN["id"]: {
        "state": "claimed", "claimed_at": NOW, "provider": "modal_gpu",
        "plan_fingerprint": RUN["fingerprint"],
        "owner_binding_sha256": submission_owner_binding(OWNER),
    }})
    lifecycle, _store, _worker, _service, _volume = make_lifecycle(store=store)

    response = lifecycle.observe(OWNER, tool, {**ARGUMENTS, "provider_handle": HANDLE})

    assert response["machine_state"]["state"] == "queued"
    assert store[RUN["id"]]["state"] == "claimed"


def test_submit_recovers_same_claim_without_spawning_twice():
    response = {"status": "accepted"}
    store = Store({RUN["id"]: {
        "state": "submitted", "response": response,
        "owner_binding_sha256": submission_owner_binding(OWNER),
        "plan_fingerprint": RUN["fingerprint"], "provider": "modal_gpu",
    }})
    lifecycle, _store, worker, _service, _volume = make_lifecycle(store=store)

    assert lifecycle.submit(OWNER, ARGUMENTS) == response
    assert worker.calls == []


def test_submit_rejects_a_claim_bound_to_another_identity():
    store = Store({RUN["id"]: {"owner_binding_sha256": "wrong"}})
    lifecycle, _store, worker, _service, _volume = make_lifecycle(store=store)

    with pytest.raises(AdapterError, match="submission_identity_conflict"):
        lifecycle.submit(OWNER, ARGUMENTS)
    assert worker.calls == []


def test_worker_success_persists_response_and_commits_volume():
    claim = {
        "state": "claimed", "owner_binding_sha256": submission_owner_binding(OWNER),
        "plan_fingerprint": RUN["fingerprint"], "provider": "modal_gpu",
    }
    store = Store({RUN["id"]: claim})
    lifecycle, _store, _worker, _service, volume = make_lifecycle(store=store)

    response = lifecycle.execute_worker(OWNER, ARGUMENTS)

    assert response["status"] == "accepted"
    assert store[RUN["id"]]["state"] == "submitted"
    assert store[RUN["id"]]["response"] == response
    assert volume.commits == 1


def test_worker_unknown_provider_outcome_is_recoverable_and_commits_journal():
    store = Store({RUN["id"]: {
        "state": "claimed", "owner_binding_sha256": submission_owner_binding(OWNER),
        "plan_fingerprint": RUN["fingerprint"], "provider": "modal_gpu",
    }})
    lifecycle, _store, _worker, _service, volume = make_lifecycle(
        store=store, service=Service(submit_error=ValueError("Kaggle submission outcome unknown")),
    )

    result = lifecycle.execute_worker(OWNER, ARGUMENTS)

    assert result == {"schema_version": 2, "status": "error", "code": "kaggle_submission_unknown"}
    assert store[RUN["id"]]["state"] == "uncertain"
    assert store[RUN["id"]]["failure_stage"] == "provider_submission"
    assert volume.commits == 1


def test_worker_preserves_unknown_zerogpu_receipt_as_uncertain_state_code():
    message = "Hugging Face ZeroGPU request state is unavailable"
    store = Store({RUN["id"]: {
        "state": "claimed", "owner_binding_sha256": submission_owner_binding(OWNER),
        "plan_fingerprint": RUN["fingerprint"], "provider": "huggingface_space",
    }})
    lifecycle, _store, _worker, _service, volume = make_lifecycle(
        store=store, service=Service(submit_error=RuntimeError(message)),
    )

    result = lifecycle.execute_worker(OWNER, ARGUMENTS)

    assert SAFE_PROVIDER_FAILURE_CODES[message] == "provider_state_unavailable"
    assert result == {"schema_version": 2, "status": "error", "code": "provider_state_unavailable"}
    assert store[RUN["id"]]["state"] == "uncertain"
    assert store[RUN["id"]]["error_code"] == "provider_state_unavailable"
    assert volume.commits == 1


def test_stale_claim_becomes_uncertain_and_cancel_does_not_resubmit():
    store = Store({RUN["id"]: {
        "state": "claimed", "claimed_at": NOW - 126,
        "owner_binding_sha256": submission_owner_binding(OWNER),
        "plan_fingerprint": RUN["fingerprint"], "provider": "modal_gpu", "run": RUN,
    }})
    lifecycle, _store, worker, _service, _volume = make_lifecycle(store=store)

    response = lifecycle.observe(OWNER, "experiment_cancel", {
        **ARGUMENTS, "provider_handle": HANDLE,
    })

    assert response["status"] == "pending"
    assert response["blocking_reason"] == "SUBMISSION_OUTCOME_UNCONFIRMED"
    assert store[RUN["id"]]["state"] == "uncertain"
    assert worker.calls == []


def test_uncertain_submission_reconciles_same_run_before_provider_observation():
    recovered_handle = {"provider": "kaggle", "job_id": "job-1"}
    recovered_response = {"machine_state": {"provider_handle": recovered_handle}}
    store = Store({RUN["id"]: {
        "state": "uncertain", "owner_binding_sha256": submission_owner_binding(OWNER),
        "plan_fingerprint": RUN["fingerprint"], "provider": "kaggle", "run": {
            **RUN, "plan": {"provider": "kaggle"},
        },
    }})
    service = Service(recovered=recovered_response)
    lifecycle, _store, worker, _service, _volume = make_lifecycle(store=store, service=service)

    response = lifecycle.observe(OWNER, "experiment_status", {
        **ARGUMENTS, "runtime_seconds": 30,
        "provider_handle": {**HANDLE, "provider": "kaggle"},
    })

    assert response["status"] == "succeeded"
    assert store[RUN["id"]]["state"] == "submitted"
    assert service.observations[0][1]["provider_handle"] == {
        **recovered_handle, "runtime_seconds": 30,
    }
    assert worker.calls == []


def test_observe_rejects_handle_with_wrong_owner_binding():
    store = Store({RUN["id"]: {
        "state": "claimed", "owner_binding_sha256": "wrong",
        "plan_fingerprint": RUN["fingerprint"], "provider": "modal_gpu",
    }})
    lifecycle, _store, _worker, _service, _volume = make_lifecycle(store=store)

    with pytest.raises(AdapterError, match="provider_handle_mismatch"):
        lifecycle.observe(OWNER, "experiment_status", {
            **ARGUMENTS, "provider_handle": HANDLE,
        })


def test_worker_spawn_failure_is_uncertain_not_terminal():
    worker = Worker(error=RuntimeError("spawn response lost"))
    lifecycle, store, _worker, _service, _volume = make_lifecycle(worker=worker)

    response = lifecycle.submit(OWNER, ARGUMENTS)

    assert response["machine_state"]["state"] == "uncertain"
    assert store[RUN["id"]]["state"] == "uncertain"
