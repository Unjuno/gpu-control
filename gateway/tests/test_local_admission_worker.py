"""Worker-time local policy and registry revalidation contracts."""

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


def test_revoked_local_policy_blocks_submit(tmp_path, monkeypatch, system):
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
    prepared = system.service.prepare_local(system.owner, candidate, "revocable-local-key", enabled,
                                             evaluate_admission(candidate, enabled, now))
    policy_path = tmp_path / "local-policy.json"
    revoked = {**enabled, "enabled": False}
    policy_path.write_text(json.dumps(revoked))
    monkeypatch.setenv("GATEWAY_LOCAL_CPU_POLICY_FILE", str(policy_path))
    with pytest.raises(GatewayError) as error:
        system.service.submit(system.owner, prepared["id"])
    assert error.value.code == "admission_revoked"
    assert system.store.read(prepared["id"])["state"] == "authorized"


def test_worker_rechecks_local_policy_before_start(tmp_path, monkeypatch, system):
    class Backend:
        started = 0
        def start(self, job):
            self.started += 1
            return {"container_id": "synthetic-test-handle"}
        def reconcile(self, job): return None
        def inspect(self, handle): raise AssertionError("revoked workload must not be inspected")
        def cancel(self, handle): raise AssertionError("no container should exist")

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
    registration = ProviderRegistration("local_cpu", "local_cpu", lambda _: True, lambda _: None)
    system.service.registry = {"local_cpu": registration}
    prepared = system.service.prepare_local(system.owner, candidate, "worker-revocation-key", enabled,
                                             evaluate_admission(candidate, enabled, now))
    saved = system.store.read(prepared["id"])
    restored = PlanV2.model_validate_json(json.dumps(saved["plan"]))
    assert evaluate_admission(restored, load_local_cpu_policy(), now).allowed
    assert plan_fingerprint(restored) == saved["fingerprint"]
    assert digest(saved["plan"]) == saved["fingerprint"]
    queued = system.service.submit(system.owner, prepared["id"])
    assert queued["state"] == "queued"
    policy_path.write_text(json.dumps({**enabled, "enabled": False}))
    backend = Backend()
    worker = Worker(system.store, system.settings, {"local_cpu": backend}, system.clock,
                    registry=system.service.registry)
    assert worker.tick()
    assert backend.started == 0
    final = system.store.read(prepared["id"])
    assert final["state"] == "expired"
    assert final["error"] == "local_policy_revoked_before_start"


def test_worker_rejects_persisted_candidate_binding_before_local_start(tmp_path, monkeypatch, system):
    class Backend:
        started = 0
        def start(self, _job):
            self.started += 1
            return {"container_id": "must-not-start"}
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
    policy_path = tmp_path / "local-policy.json"
    policy_path.write_text(json.dumps(enabled))
    monkeypatch.setenv("GATEWAY_LOCAL_CPU_POLICY_FILE", str(policy_path))
    monkeypatch.setenv("GATEWAY_WORKLOADS_JSON", json.dumps({
        "cpu-smoke-v1": workload.model_dump(mode="json")}, allow_nan=False))
    registration = ProviderRegistration("local_cpu", "local_cpu", lambda _: True, lambda _: None)
    system.service.registry = {"local_cpu": registration}
    candidate = plan_for_workload(workload_name="cpu-smoke-v1",
        workload_manifest=workload.model_dump(mode="json"), repository="Unjuno/gpu-control",
        source_sha="a" * 40, parameters={}, runtime_seconds=20,
        max_cost_usd="0.00", now=now, policy=enabled)
    prepared = system.service.prepare_local(system.owner, candidate, "worker-bound-key-0001",
        enabled, evaluate_admission(candidate, enabled, now))
    assert system.service.submit(system.owner, prepared["id"])["state"] == "queued"

    selected_plan = candidate.model_copy(update={
        "selection_binding": CandidateBinding(
            workload_fingerprint="sha256:" + "d" * 64,
            provider="local_cpu", resource_id="local-cpu",
            evidence_fingerprint="sha256:" + "e" * 64,
        ),
    })
    with system.store.transaction() as connection:
        connection.execute(update(runs).where(runs.c.id == prepared["id"]).values(
            plan=plan_payload(selected_plan), fingerprint=plan_fingerprint(selected_plan)))

    backend = Backend()
    worker = Worker(system.store, system.settings, {"local_cpu": backend}, system.clock,
                    registry=system.service.registry)
    assert worker.tick()

    final = system.store.read(prepared["id"])
    assert backend.started == 0
    assert final["state"] == "expired"
    assert final["error"] == "local_workload_changed_before_start"


def test_submit_rejects_local_plan_after_registry_manifest_changes(tmp_path, monkeypatch, system):
    workload = Workload(provider="local_cpu", image_digest="sha256:" + "c" * 64,
        execution_profile="smoke", requires_gpu=False, source_repository="Unjuno/gpu-control",
        source_sha="a" * 40, max_runtime_seconds=30, max_cost_usd="0.01",
        parameter_schema={"type": "object", "properties": {}, "additionalProperties": False})
    system.service.workloads["cpu-smoke-v1"] = workload
    now = int(system.clock())
    enabled = policy(valid_until=now + 60)
    policy_path = tmp_path / "local-policy.json"
    policy_path.write_text(json.dumps(enabled))
    monkeypatch.setenv("GATEWAY_LOCAL_CPU_POLICY_FILE", str(policy_path))
    candidate = plan_for_workload(workload_name="cpu-smoke-v1",
        workload_manifest=workload.model_dump(mode="json"), repository="Unjuno/gpu-control",
        source_sha="a" * 40, parameters={}, runtime_seconds=20, max_cost_usd="0.00",
        now=now, policy=enabled)
    prepared = system.service.prepare_local(system.owner, candidate, "registry-change-submit-0001",
        enabled, evaluate_admission(candidate, enabled, now))

    system.service.workloads["cpu-smoke-v1"] = workload.model_copy(
        update={"image_digest": "sha256:" + "d" * 64})
    with pytest.raises(GatewayError) as error:
        system.service.submit(system.owner, prepared["id"])
    assert error.value.code == "admission_revoked"
    assert system.store.read(prepared["id"])["state"] == "authorized"


def test_worker_rechecks_configured_registry_before_local_start(tmp_path, monkeypatch, system):
    class Backend:
        started = 0
        def start(self, _job):
            self.started += 1
            return {"container_id": "must-not-start"}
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
    policy_path = tmp_path / "local-policy.json"
    policy_path.write_text(json.dumps(enabled))
    monkeypatch.setenv("GATEWAY_LOCAL_CPU_POLICY_FILE", str(policy_path))
    monkeypatch.setenv("GATEWAY_WORKLOADS_JSON", json.dumps({
        "cpu-smoke-v1": workload.model_dump(mode="json")}, allow_nan=False))
    candidate = plan_for_workload(workload_name="cpu-smoke-v1",
        workload_manifest=workload.model_dump(mode="json"), repository="Unjuno/gpu-control",
        source_sha="a" * 40, parameters={}, runtime_seconds=20, max_cost_usd="0.00",
        now=now, policy=enabled)
    registration = ProviderRegistration("local_cpu", "local_cpu", lambda _: True, lambda _: None)
    system.service.registry = {"local_cpu": registration}
    prepared = system.service.prepare_local(system.owner, candidate, "registry-change-worker-0001",
        enabled, evaluate_admission(candidate, enabled, now))
    queued = system.service.submit(system.owner, prepared["id"])
    assert queued["state"] == "queued"

    changed = workload.model_copy(update={"image_digest": "sha256:" + "d" * 64})
    monkeypatch.setenv("GATEWAY_WORKLOADS_JSON", json.dumps({
        "cpu-smoke-v1": changed.model_dump(mode="json")}, allow_nan=False))
    backend = Backend()
    worker = Worker(system.store, system.settings, {"local_cpu": backend}, system.clock,
                    registry=system.service.registry)
    assert worker.tick()
    saved = system.store.read(prepared["id"])
    assert backend.started == 0
    assert saved["state"] == "expired"
    assert saved["error"] == "local_workload_changed_before_start"


@pytest.mark.parametrize("bad_registry", [None, "not-json", "invalid-schema"])
def test_worker_fails_closed_when_current_registry_is_missing_or_invalid(
        tmp_path, monkeypatch, system, bad_registry):
    class Backend:
        started = 0
        def start(self, _job):
            self.started += 1
            return {"container_id": "must-not-start"}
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
    policy_path = tmp_path / "local-policy.json"
    policy_path.write_text(json.dumps(enabled))
    monkeypatch.setenv("GATEWAY_LOCAL_CPU_POLICY_FILE", str(policy_path))
    monkeypatch.setenv("GATEWAY_WORKLOADS_JSON", json.dumps({
        "cpu-smoke-v1": workload.model_dump(mode="json")}, allow_nan=False))
    candidate = plan_for_workload(workload_name="cpu-smoke-v1",
        workload_manifest=workload.model_dump(mode="json"), repository="Unjuno/gpu-control",
        source_sha="a" * 40, parameters={}, runtime_seconds=20, max_cost_usd="0.00",
        now=now, policy=enabled)
    registration = ProviderRegistration("local_cpu", "local_cpu", lambda _: True, lambda _: None)
    system.service.registry = {"local_cpu": registration}
    prepared = system.service.prepare_local(system.owner, candidate, "registry-unavailable-" + str(bad_registry),
        enabled, evaluate_admission(candidate, enabled, now))
    queued = system.service.submit(system.owner, prepared["id"])
    assert queued["state"] == "queued"

    if bad_registry is None:
        monkeypatch.delenv("GATEWAY_WORKLOADS_JSON")
    elif bad_registry == "invalid-schema":
        invalid = workload.model_dump(mode="json")
        invalid["parameter_schema"] = {"type": "not-a-json-schema-type"}
        monkeypatch.setenv("GATEWAY_WORKLOADS_JSON", json.dumps({"cpu-smoke-v1": invalid}))
    else:
        monkeypatch.setenv("GATEWAY_WORKLOADS_JSON", bad_registry)
    backend = Backend()
    worker = Worker(system.store, system.settings, {"local_cpu": backend}, system.clock,
                    registry=system.service.registry)
    assert worker.tick()
    saved = system.store.read(prepared["id"])
    assert backend.started == 0
    assert saved["state"] == "expired"
    assert saved["error"] == "local_workload_registry_unavailable"
    assert saved["cleanup_state"] == "not_required"
    assert saved["result"]["failure_code"] == "local_workload_registry_unavailable"
