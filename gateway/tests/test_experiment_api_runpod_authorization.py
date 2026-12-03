import base64
from dataclasses import replace
import json

from sqlalchemy import select

from gpu_gateway.backends import Observation, ProviderAccountLeaseRequest
from gpu_gateway.migrations import provider_account_leases
from gpu_gateway.provider_account_scope import derive_provider_account_scope
from gpu_gateway.registry import ProviderRegistration
from gpu_gateway.service import digest
from gpu_gateway.run_schema import control, runs
from gpu_gateway.worker import Worker


def test_worker_runpod_candidate_reserves_hmac_lease_and_uses_persisted_challenge(system):
    run_id = "d" * 32
    owner = system.owner.owner
    now = int(system.clock())
    challenge = {"template_id": "template-test", "name": "gpu-control-" + run_id}
    plan = {
        "schema_version": 1,
        "provider": "runpod",
        "runtime_seconds": 120,
        "max_cost_usd": "0.10",
        "selection_binding": {"provider": "runpod", "resource_id": "gpu-resource-1"},
        "cost_evidence": {"classification": "FREE", "additional_cost_usd": "0"},
        "workload_manifest": {"quote_expires_at": now + 600,
                              "quoted_usd_per_hour": "0"},
    }
    fingerprint = digest(plan)
    with system.store.transaction() as connection:
        connection.execute(runs.insert().values(
            id=run_id, owner=owner, idempotency_key="runpod-lease-worker-test",
            request_hash="c" * 64, fingerprint=fingerprint, plan=plan,
            state="queued", created_at=now, started_at=0,
            approved_until=now + 600, approval_id="approval-test",
            handle=None, result=None, error="", lease_until=0, lease_token="",
            cancel_requested=False, slot_reserved=True, record_version=1,
            cleanup_state="unknown", finished_at=None, result_manifest=None,
            admission=None, attempt=0, submission_intent=None, last_observed_at=None,
        ))
        connection.execute(control.update().where(control.c.id == 1).values(active_count=1))
    hmac_key = b"account-scope-hmac-key-for-worker-test"
    system.service.settings = replace(
        system.service.settings, runpod_api_key="worker-runpod-credential",
        runpod_account_scope_id="runpod-primary",
        provider_account_scope_hmac_key_b64=base64.b64encode(hmac_key).decode("ascii"),
    )

    class FakeRunPodCandidateBackend:
        passed_challenge = None
        reconciled_challenge = None
        create_calls = 0

        def prepare_provider_account_lease(self, _job):
            return ProviderAccountLeaseRequest("c" * 64, "allocation-decision-1", challenge)

        def start_candidate_bound_with_account_lease(self, _job, request_challenge):
            self.create_calls += 1
            self.passed_challenge = request_challenge
            return {"pod_id": "fake-runpod-pod-1"}

        def reconcile_candidate_bound_with_account_lease(self, _job, request_challenge):
            self.reconciled_challenge = request_challenge
            return {"pod_id": "fake-runpod-pod-1"}

        def provider_job_id(self, handle):
            return handle["pod_id"]

        def start_candidate_bound(self, _job):
            raise AssertionError("RunPod create must receive the persisted challenge")

        def validate_candidate_observation(self, _job, _observation): return True
        def capture(self, _handle): return Observation("running")
        def cancel(self, _handle): pass
        def reconcile(self, _job): return None
        def cleanup(self, _handle): pass
        def is_clean(self, _handle): return False

    backend = FakeRunPodCandidateBackend()
    registration = ProviderRegistration(
        "runpod", "fake_runpod_candidate", lambda _settings: True,
        lambda _settings: backend, supports_candidate_binding=True,
    )
    worker = Worker(system.store, system.service.settings, {"runpod": backend},
                    system.clock, registry={"runpod": registration})
    assert worker.tick() is True

    saved = system.store.read(run_id)
    expected_scope = derive_provider_account_scope(
        "runpod", "runpod-primary", hmac_key)
    assert saved["state"] == "running"
    assert backend.passed_challenge == challenge
    assert saved["handle"] == {"pod_id": "fake-runpod-pod-1"}
    assert saved["submission_intent"]["account_scope"] == expected_scope
    assert saved["submission_intent"]["authorization_id"] == "allocation-decision-1"
    assert "worker-runpod-credential" not in json.dumps(saved["submission_intent"])
    assert backend.passed_challenge == challenge
    with system.store.engine.connect() as connection:
        lease = connection.execute(select(provider_account_leases)).mappings().one()
    assert lease["state"] == "active"
    assert lease["provider_job_id"] == "fake-runpod-pod-1"
    assert lease["request_challenge"] == challenge

    # Simulate a worker crash after the provider lease became active but before
    # the handle was durably visible to the successor.
    with system.store.transaction() as connection:
        connection.execute(runs.update().where(runs.c.id == run_id).values(
            state="submit_unknown", handle=None, lease_until=0,
        ))
    assert worker.tick() is True
    recovered = system.store.read(run_id)
    assert recovered["state"] == "running"
    assert recovered["handle"] == {"pod_id": "fake-runpod-pod-1"}
    assert backend.reconciled_challenge == challenge
    assert backend.create_calls == 1

def test_worker_runpod_paid_candidate_stays_blocked_without_persisted_signed_authorization(system):
    run_id = "f" * 32
    owner = system.owner.owner
    now = int(system.clock())
    plan = {
        "schema_version": 1, "provider": "runpod", "runtime_seconds": 120,
        "max_cost_usd": "0.10",
        "selection_binding": {"provider": "runpod", "resource_id": "gpu-resource-1"},
        "cost_evidence": {"classification": "PAID", "additional_cost_usd": "0.05"},
        "workload_manifest": {"quote_expires_at": now + 600,
                              "quoted_usd_per_hour": "0.05"},
    }
    fingerprint = digest(plan)
    with system.store.transaction() as connection:
        connection.execute(runs.insert().values(
            id=run_id, owner=owner, idempotency_key="runpod-paid-no-persisted-auth-test",
            request_hash="d" * 64, fingerprint=fingerprint, plan=plan,
            state="queued", created_at=now, started_at=0,
            approved_until=now + 600, approval_id="approval-test",
            handle=None, result=None, error="", lease_until=0, lease_token="",
            cancel_requested=False, slot_reserved=True, record_version=1,
            cleanup_state="unknown", finished_at=None, result_manifest=None,
            admission=None, attempt=0, submission_intent=None, last_observed_at=None,
        ))
        connection.execute(control.update().where(control.c.id == 1).values(active_count=1))

    class FakeRunPodBackend:
        started = 0

        def prepare_provider_account_lease(self, _job):
            return ProviderAccountLeaseRequest("c" * 64, "paid-auth-test", {
                "template_id": "template-test", "name": "gpu-control-" + run_id,
            })

        def start_candidate_bound_with_account_lease(self, _job, _challenge):
            self.started += 1
            return {"pod_id": "must-not-create"}

        def reconcile_candidate_bound_with_account_lease(self, _job, _challenge): return None
        def provider_job_id(self, handle): return handle["pod_id"]
        def validate_paid_authorization(self, _job): return True
        def start_candidate_bound(self, _job): raise AssertionError("legacy create path is forbidden")
        def validate_candidate_observation(self, _job, _observation): return True
        def capture(self, _handle): return Observation("running")
        def cancel(self, _handle): pass
        def reconcile(self, _job): return None
        def cleanup(self, _handle): pass
        def is_clean(self, _handle): return False

    backend = FakeRunPodBackend()
    registration = ProviderRegistration(
        "runpod", "fake_runpod_candidate", lambda _settings: True,
        lambda _settings: backend, supports_candidate_binding=True,
        supports_paid_execution=True,
    )
    worker = Worker(system.store, system.service.settings, {"runpod": backend},
                    system.clock, registry={"runpod": registration})
    assert worker.tick() is True

    saved = system.store.read(run_id)
    assert saved["state"] == "failed"
    assert saved["error"] == "runpod_authorization_persistence_unavailable"
    assert saved["submission_intent"] is None
    assert backend.started == 0
    with system.store.engine.connect() as connection:
        assert connection.execute(select(provider_account_leases.c.run_id)).first() is None
