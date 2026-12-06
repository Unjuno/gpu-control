"""Worker authorization and dispatch-fencing integration contracts."""

from dataclasses import replace
from decimal import Decimal

from sqlalchemy import select, update

from experiment_api_test_support import (
    REPOSITORY, SOURCE_SHA, _seed_bound_gpu_candidate, _write_bound_gpu_candidate,
)
from gpu_gateway.experiment_api import invoke
from gpu_gateway.registry import ProviderRegistration
from gpu_gateway.run_schema import control, runs
from gpu_gateway.service import Prepare, Principal
from gpu_gateway.worker import Worker


def test_worker_rejects_paid_candidate_without_run_specific_permit_before_intent(system, monkeypatch):
    _seed_bound_gpu_candidate(system)
    system.service.registry["modal"] = ProviderRegistration(
        "modal", "modal_sandbox", lambda _: True, lambda _: None,
        supports_candidate_binding=True, supports_paid_execution=True,
    )
    prepared = invoke(system.service, system.owner, "experiment_prepare", {
        "repository": REPOSITORY, "commit": SOURCE_SHA, "workload": "gpu",
        "parameters": {}, "runtime_seconds": 120, "max_cost_usd": "0.10",
        "requires_gpu": True, "idempotency_key": "paid-gpu-worker-permit-001",
    })
    run_id = prepared["machine_state"]["run_id"]
    run = system.service.get(system.owner, run_id)
    browser = Principal(system.owner.owner, system.owner.scopes, browser=True)
    system.service.approve(browser, run_id, run["fingerprint"])
    assert system.service.submit(system.owner, run_id)["state"] == "queued"
    monkeypatch.setattr("gpu_gateway.worker_submission.load_workloads",
                        lambda _source=None: system.service.workloads)

    class Backend:
        started = 0

        def start_candidate_bound(self, _job):
            self.started += 1
            raise AssertionError("provider must not be called without a paid permit")

        def validate_paid_authorization(self, _job):
            return False

        def validate_candidate_observation(self, _job, _observation):
            return True

        def reconcile(self, _job):
            return None

        def cancel(self, _handle):
            raise AssertionError("no provider handle should exist")

        def capture(self, _handle):
            raise AssertionError("no provider handle should exist")

        def cleanup(self, _handle):
            raise AssertionError("no provider handle should exist")

        def is_clean(self, _handle):
            return False

    backend = Backend()
    worker = Worker(system.store, system.service.settings, {"modal": backend},
                    system.clock, registry=system.service.registry)
    assert worker.tick() is True
    saved = system.store.read(run_id)
    assert saved["state"] == "failed"
    assert saved["error"] == "paid_authorization_invalid"
    assert saved["submission_intent"] is None
    assert backend.started == 0
    with system.store.engine.connect() as connection:
        assert connection.execute(select(control.c.active_count)).scalar_one() == 0


def test_worker_rechecks_bound_gpu_evidence_immediately_before_backend_start(system, monkeypatch):
    _, evidence, private_pem, key_id, expires_at = _seed_bound_gpu_candidate(system)
    system.service.registry["modal"] = ProviderRegistration(
        "modal", "modal_sandbox", lambda _: True, lambda _: None,
        supports_candidate_binding=True, supports_paid_execution=True,
    )
    prepared = invoke(system.service, system.owner, "experiment_prepare", {
        "repository": REPOSITORY, "commit": SOURCE_SHA, "workload": "gpu",
        "parameters": {}, "runtime_seconds": 120, "max_cost_usd": "0.10",
        "requires_gpu": True, "idempotency_key": "bound-gpu-worker-0001",
    })
    run_id = prepared["machine_state"]["run_id"]
    run = system.service.get(system.owner, run_id)
    browser = Principal(system.owner.owner, system.owner.scopes, browser=True)
    system.service.approve(browser, run_id, run["fingerprint"])
    assert system.service.submit(system.owner, run_id)["state"] == "queued"

    changed = replace(evidence, max_cpu_cores=Decimal("9"))
    _write_bound_gpu_candidate(system, changed, private_pem, key_id, version=2,
                               observed_at=int(system.clock()), expires_at=expires_at)
    monkeypatch.setattr("gpu_gateway.worker_submission.load_workloads",
                        lambda _source=None: system.service.workloads)

    class Backend:
        started = 0

        def start(self, _job):
            self.started += 1
            return {"id": "must-not-start"}

        def inspect(self, _handle):
            raise AssertionError("not expected")

        def cancel(self, _handle):
            raise AssertionError("not expected")

        def reconcile(self, _job):
            raise AssertionError("not expected")

    backend = Backend()
    worker = Worker(system.store, system.service.settings, {"modal": backend},
                    system.clock, registry=system.service.registry)
    assert worker.tick() is True
    saved = system.store.read(run_id)
    assert backend.started == 0
    assert saved["state"] == "expired"
    assert saved["error"] == "provider_evidence_stale"
    with system.store.engine.connect() as connection:
        assert connection.execute(select(control.c.active_count)).scalar_one() == 0


def test_worker_does_not_start_provider_if_cancel_wins_dispatch_claim(system, monkeypatch):
    prepared = system.service.prepare(
        system.owner,
        Prepare(workload="demo", parameters={}, runtime_seconds=30,
                max_cost_usd="0.10", idempotency_key="cancel-before-dispatch-001"),
    )
    run_id = prepared["id"]
    system.service.approve(system.browser, run_id, prepared["fingerprint"])
    system.service.submit(system.owner, run_id)

    class Backend:
        started = 0

        def start(self, _job):
            self.started += 1
            return {"id": "must-not-start"}

    backend = Backend()
    original_confirm = system.store.confirm_submission_dispatch

    def cancel_then_claim(**kwargs):
        system.service.cancel(system.owner, run_id)
        return original_confirm(**kwargs)

    monkeypatch.setattr(system.store, "confirm_submission_dispatch", cancel_then_claim)
    worker = Worker(system.store, system.service.settings, {"demo": backend},
                    system.clock, registry=system.service.registry)

    assert worker.tick() is True
    saved = system.store.read(run_id)
    assert saved["cancel_requested"] is True
    assert saved["state"] == "cancelled"
    assert saved["error"] == "cancelled_before_submission"
    assert backend.started == 0
    with system.store.engine.connect() as connection:
        assert connection.execute(select(control.c.active_count)).scalar_one() == 0


def test_worker_does_not_start_provider_if_lease_expires_before_dispatch_claim(system, monkeypatch):
    prepared = system.service.prepare(
        system.owner,
        Prepare(workload="demo", parameters={}, runtime_seconds=30,
                max_cost_usd="0.10", idempotency_key="lease-expires-before-dispatch-001"),
    )
    run_id = prepared["id"]
    system.service.approve(system.browser, run_id, prepared["fingerprint"])
    system.service.submit(system.owner, run_id)

    class Backend:
        started = 0

        def start(self, _job):
            self.started += 1
            return {"id": "must-not-start"}

    backend = Backend()
    original_confirm = system.store.confirm_submission_dispatch

    def expire_lease_before_claim(**kwargs):
        system.clock.advance(121)
        return original_confirm(**kwargs)

    monkeypatch.setattr(system.store, "confirm_submission_dispatch", expire_lease_before_claim)
    worker = Worker(system.store, system.service.settings, {"demo": backend},
                    system.clock, registry=system.service.registry)

    assert worker.tick() is True
    saved = system.store.read(run_id)
    assert saved["attempt"] == 1
    assert saved["submission_intent"]["phase"] == "dispatching"
    assert backend.started == 0


def test_worker_expires_run_if_approval_expires_before_dispatch_claim(system, monkeypatch):
    prepared = system.service.prepare(
        system.owner,
        Prepare(workload="demo", parameters={}, runtime_seconds=30,
                max_cost_usd="0.10", idempotency_key="approval-expires-before-dispatch-001"),
    )
    run_id = prepared["id"]
    system.service.approve(system.browser, run_id, prepared["fingerprint"])
    system.service.submit(system.owner, run_id)

    class Backend:
        started = 0

        def start(self, _job):
            self.started += 1
            return {"id": "must-not-start"}

    backend = Backend()
    original_confirm = system.store.confirm_submission_dispatch

    def expire_approval_before_claim(**kwargs):
        with system.store.transaction() as connection:
            connection.execute(runs.update().where(runs.c.id == run_id).values(
                approved_until=int(system.clock()) + 1,
            ))
        system.clock.advance(2)
        return original_confirm(**kwargs)

    monkeypatch.setattr(system.store, "confirm_submission_dispatch", expire_approval_before_claim)
    worker = Worker(system.store, system.service.settings, {"demo": backend},
                    system.clock, registry=system.service.registry)

    assert worker.tick() is True
    saved = system.store.read(run_id)
    assert saved["state"] == "expired"
    assert saved["error"] == "approval_expired_before_submission"
    assert backend.started == 0
