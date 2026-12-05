"""Worker execution, recovery, cancellation, and cleanup contracts."""

from sqlalchemy import update

from gpu_gateway.backends import DemoBackend
from gpu_gateway.service import Prepare
from gpu_gateway.store import runs
from gpu_gateway.worker import Worker
from service_test_support import queue, slots


def test_demo_worker_end_to_end_and_restart(system):
    run = queue(system)
    worker = Worker(system.store, system.settings, {"demo": DemoBackend()}, system.clock)
    assert worker.tick()
    assert system.store.read(run["id"])["state"] == "running"
    # Reconstruct the worker to prove state is not kept only in its Python process.
    system.clock.advance(2)
    assert Worker(system.store, system.settings, {"demo": DemoBackend()}, system.clock).tick()
    final = system.service.get(system.owner, run["id"])
    assert final["state"] == "succeeded"
    assert final["result"]["simulation"] is True
    assert final["result"]["gpu_used"] is False
    assert slots(system) == 0
    assert not worker.tick()


def test_expired_queued_approval_never_starts(system):
    run = queue(system)
    system.clock.advance(901)

    class NeverStart(DemoBackend):
        def start(self, run):
            raise AssertionError("Should not start")

    Worker(system.store, system.settings, {"demo": NeverStart()}, system.clock).tick()
    assert system.store.read(run["id"])["state"] == "expired"
    assert slots(system) == 0


def test_cancel_before_start_is_idempotent(system):
    run = queue(system)
    for _ in range(3):
        assert system.service.cancel(system.owner, run["id"])["state"] == "cancelled"
    assert slots(system) == 0


def test_submission_timeout_never_blindly_retries(system):
    run = queue(system)

    class Ambiguous(DemoBackend):
        calls = 0

        def start(self, run):
            self.calls += 1
            raise TimeoutError("provider accepted but reply was lost")

        def reconcile(self, run):
            return None

    backend = Ambiguous()
    worker = Worker(system.store, system.settings, {"demo": backend}, system.clock)
    for _ in range(4):
        worker.tick()
        system.clock.advance(31)
    assert backend.calls == 1
    final = system.store.read(run["id"])
    assert final["state"] == "submit_unknown"
    assert final["last_observed_at"] == system.clock() - 31
    assert system.service.get(system.owner, run["id"])["last_observed_at"] == final["last_observed_at"]
    assert slots(system) == 1


def test_reconciliation_recovers_handle_without_resubmission(system):
    run = queue(system)

    class Ambiguous(DemoBackend):
        calls = 0

        def start(self, run):
            self.calls += 1
            raise TimeoutError()

        def reconcile(self, _run):
            return {"id": run["id"], "parameters": {}}

    backend = Ambiguous()
    worker = Worker(system.store, system.settings, {"demo": backend}, system.clock)
    worker.tick()
    system.clock.advance(6)
    worker.tick()
    assert backend.calls == 1
    assert system.store.read(run["id"])["state"] == "succeeded"
    assert slots(system) == 0


def test_slow_provider_start_cannot_overwrite_recovery_lease_or_duplicate_submit(system):
    prepared = system.service.prepare(
        system.owner,
        Prepare(
            workload="demo", idempotency_key="slow-start-lease-fence-0001", runtime_seconds=600
        ),
    )
    system.service.approve(system.browser, prepared["id"], prepared["fingerprint"])
    run = system.service.submit(system.owner, prepared["id"])

    class SlowStart(DemoBackend):
        calls = 0
        recovery_claim = None

        def start(self, job):
            self.calls += 1
            # Simulate a provider call that outlives its lease. A second worker
            # claims the ambiguous submission while the original call is in flight.
            system.clock.advance(121)
            self.recovery_claim = Worker(
                system.store, system.settings, {"demo": self}, system.clock
            ).claim()
            return super().start(job)

        def reconcile(self, _job):
            raise AssertionError("the slow worker persisted its returned handle")

    backend = SlowStart()
    first = Worker(system.store, system.settings, {"demo": backend}, system.clock)
    assert first.tick()
    after_start = system.store.read(run["id"])
    assert backend.calls == 1
    assert backend.recovery_claim is not None
    assert backend.recovery_claim["state"] == "submit_unknown"
    assert after_start["state"] == "submit_unknown"
    assert after_start["handle"]["id"] == run["id"]

    # The replacement waits for its own lease, then observes the persisted
    # resource. It must not invoke start or reconcile a second submission.
    system.clock.advance(121)
    assert Worker(system.store, system.settings, {"demo": backend}, system.clock).tick()
    final = system.store.read(run["id"])
    assert backend.calls == 1
    assert final["state"] == "succeeded"
    assert final["result"]["simulation"] is True
    assert final["last_observed_at"] == system.clock()
    assert slots(system) == 0


def test_cleanup_failure_remains_visible_and_does_not_free_slot(system):
    run = queue(system)

    class BadCancel(DemoBackend):
        def cancel(self, handle):
            raise RuntimeError("secret MUST NOT enter user-visible error")

    backend = BadCancel()
    worker = Worker(system.store, system.settings, {"demo": backend}, system.clock)
    worker.tick()
    system.service.cancel(system.owner, run["id"])
    system.clock.advance(2)
    worker.tick()
    final = system.service.get(system.owner, run["id"])
    assert final["state"] == "running"
    assert final["error"] == "provider_observation_or_cleanup_failed"
    assert slots(system) == 1


def test_tampered_plan_does_not_start(system):
    run = queue(system)
    with system.store.transaction() as connection:
        data = dict(system.store.read(run["id"])["plan"])
        data["runtime_seconds"] = 3600
        connection.execute(update(runs).where(runs.c.id == run["id"]).values(plan=data))
    Worker(system.store, system.settings, {"demo": DemoBackend()}, system.clock).tick()
    assert system.store.read(run["id"])["error"] == "plan_integrity_failed"
