"""Local worker artifact and result binding contracts."""

from decimal import Decimal
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select, update

from gpu_gateway.admission import evaluate_admission, load_local_cpu_policy, plan_for_workload
from gpu_gateway.workload_registry import Workload
from gpu_gateway.contracts import (CandidateBinding, CostEvidence, PlanV2, plan_fingerprint, plan_payload)
from gpu_gateway.service import GatewayError, digest
from gpu_gateway.run_schema import control, runs
from gpu_gateway.registry import ProviderRegistration
from gpu_gateway.worker import Worker
from local_admission_test_support import plan, policy


def test_worker_rechecks_artifact_headroom_before_start(tmp_path, monkeypatch, system):
    class Backend:
        started = 0
        def start(self, _job):
            self.started += 1
            return {"container_id": "synthetic-test-handle"}
        def reconcile(self, _job): raise AssertionError("no container should exist")
        def inspect(self, _handle): raise AssertionError("no container should exist")
        def cancel(self, _handle): raise AssertionError("no container should exist")

    workload = Workload(provider="local_cpu", image_digest="sha256:" + "c" * 64,
        execution_profile="smoke", requires_gpu=False, source_repository="Unjuno/gpu-control",
        source_sha="a" * 40, max_runtime_seconds=30, max_cost_usd="0.01",
        parameter_schema={"type": "object", "properties": {}, "additionalProperties": False})
    system.service.workloads["cpu-smoke-v1"] = workload
    now = int(system.clock())
    enabled = policy(valid_until=now + 60)
    candidate = plan_for_workload(workload_name="cpu-smoke-v1", workload_manifest=workload.model_dump(mode="json"),
        repository="Unjuno/gpu-control", source_sha="a" * 40, parameters={}, runtime_seconds=20,
        max_cost_usd="0.00", now=now, policy=enabled)
    policy_path = tmp_path / "local-policy.json"
    policy_path.write_text(json.dumps(enabled))
    monkeypatch.setenv("GATEWAY_LOCAL_CPU_POLICY_FILE", str(policy_path))
    monkeypatch.setenv("GATEWAY_WORKLOADS_JSON", json.dumps({
        "cpu-smoke-v1": workload.model_dump(mode="json")}, allow_nan=False))
    artifact_root = tmp_path / "artifacts"
    artifact_root.mkdir()
    system.settings = replace(system.settings, artifact_dir=str(artifact_root),
                              artifact_min_free_bytes=10 * 1024 * 1024)
    system.service.settings = system.settings
    original_stat = Path.stat

    def different_devices(path, *args, **kwargs):
        result = original_stat(path, *args, **kwargs)
        return SimpleNamespace(st_dev=2 if path == artifact_root else result.st_dev,
                               st_mode=result.st_mode)

    monkeypatch.setattr("gpu_gateway.artifacts.Path.stat", different_devices)
    monkeypatch.setattr("gpu_gateway.artifacts.os.statvfs", lambda _: SimpleNamespace(
        f_bavail=8, f_frsize=1024 * 1024))
    registration = ProviderRegistration("local_cpu", "local_cpu", lambda _: True, lambda _: None)
    system.service.registry = {"local_cpu": registration}
    prepared = system.service.prepare_local(system.owner, candidate, "worker-capacity-key", enabled,
                                             evaluate_admission(candidate, enabled, now))
    queued = system.service.submit(system.owner, prepared["id"])
    assert queued["state"] == "queued"

    backend = Backend()
    worker = Worker(system.store, system.settings, {"local_cpu": backend}, system.clock,
                    registry=system.service.registry)
    assert worker.tick()
    final = system.store.read(prepared["id"])
    with system.store.engine.connect() as connection:
        active = connection.execute(select(control.c.active_count)).scalar_one()
    assert backend.started == 0
    assert final["state"] == "failed"
    assert final["error"] == "ARTIFACT_STORAGE_UNAVAILABLE"
    assert final["submission_intent"] is None
    assert active == 0


def test_worker_rejects_result_with_wrong_source_binding(system):
    from gpu_gateway.service import Prepare

    legacy = system.service.prepare(system.owner, Prepare(workload="demo", idempotency_key="binding-test-0001"))
    expected_plan = plan()
    fingerprint = plan_fingerprint(expected_plan)
    with system.store.transaction() as connection:
        connection.execute(update(control).where(control.c.id == 1).values(active_count=1))
        connection.execute(update(runs).where(runs.c.id == legacy["id"]).values(
            plan=expected_plan.model_dump(mode="json"), fingerprint=fingerprint,
            state="running", slot_reserved=True, lease_token="worker-token"))
    job = system.store.read(legacy["id"])
    result = {"schema_version": 2, "run_id": legacy["id"], "source_sha": "e" * 40,
              "plan_fingerprint": fingerprint, "provider": "local_cpu", "simulation": False,
              "gpu_used": False, "device": "cpu", "exit_code": 0, "started_at": 100,
              "finished_at": 101, "runtime_seconds": 1.0, "metrics": {}, "checks": [],
              "checksum": None, "artifacts": [], "known_cost_usd": "0",
              "cost_classification": "LOCAL", "cleanup_state": "complete"}
    worker = Worker(system.store, system.settings, {}, system.clock)
    worker.finish({**job, "lease_token": "worker-token"}, "succeeded", result)
    saved = system.store.read(legacy["id"])
    assert saved["state"] == "failed"
    assert saved["error"] == "result_integrity_failed"
    assert saved["cleanup_state"] == "unknown"


@pytest.mark.parametrize("field,value", [
    ("provider", "modal"),
    ("image_digest", "sha256:" + "e" * 64),
    ("image_digest", None),
])
def test_worker_rejects_result_with_wrong_provider_or_image_binding(system, field, value):
    from gpu_gateway.service import Prepare

    legacy = system.service.prepare(system.owner, Prepare(
        workload="demo", idempotency_key="binding-test-0002"))
    expected_plan = plan()
    fingerprint = plan_fingerprint(expected_plan)
    with system.store.transaction() as connection:
        connection.execute(update(control).where(control.c.id == 1).values(active_count=1))
        connection.execute(update(runs).where(runs.c.id == legacy["id"]).values(
            plan=expected_plan.model_dump(mode="json"), fingerprint=fingerprint,
            state="running", slot_reserved=True, lease_token="worker-token"))
    job = system.store.read(legacy["id"])
    result = {"schema_version": 2, "run_id": legacy["id"],
              "source_sha": expected_plan.source_sha,
              "plan_fingerprint": fingerprint, "provider": "local_cpu",
              "image_digest": expected_plan.image_digest, "simulation": False,
              "gpu_used": False, "device": "cpu", "exit_code": 0,
              "started_at": 100, "finished_at": 101, "runtime_seconds": 1.0,
              "metrics": {}, "checks": [], "checksum": None, "artifacts": [],
              "known_cost_usd": "0", "cost_classification": "LOCAL",
              "cleanup_state": "complete"}
    result[field] = value
    worker = Worker(system.store, system.settings, {}, system.clock)
    worker.finish({**job, "lease_token": "worker-token"}, "succeeded", result)

    saved = system.store.read(legacy["id"])
    assert saved["state"] == "failed"
    assert saved["error"] == "result_integrity_failed"
    assert saved["cleanup_state"] == "unknown"
