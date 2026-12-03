"""Local plan identity and authorization contracts."""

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


def test_local_plan_idempotency_and_policy_authority_are_distinct(system):
    workload = Workload(provider="local_cpu", image_digest="sha256:" + "c" * 64,
        execution_profile="smoke", requires_gpu=False, source_repository="Unjuno/gpu-control",
        source_sha="a" * 40, max_runtime_seconds=30, max_cost_usd="0.01",
        parameter_schema={"type": "object", "properties": {"value": {"type": "string"}}, "additionalProperties": False})
    system.service.workloads["cpu-smoke-v1"] = workload
    now = int(system.clock())
    local_policy = policy(valid_until=now + 60)
    candidate = plan_for_workload(workload_name="cpu-smoke-v1", workload_manifest=workload.model_dump(mode="json"),
        repository="Unjuno/gpu-control", source_sha="a" * 40, parameters={"value": "first"}, runtime_seconds=20,
        max_cost_usd="0.00", now=now, policy=local_policy)
    decision = evaluate_admission(candidate, local_policy, now=now)
    first = system.service.prepare_local(system.owner, candidate, "stable-local-key", local_policy, decision)
    repeated = system.service.prepare_local(system.owner, candidate, "stable-local-key", local_policy, decision)
    assert first["id"] == repeated["id"]
    stored = system.store.read(first["id"])
    assert stored["admission"]["mode"] == "local_policy"
    assert stored["approval_id"] == ""
    with pytest.raises(GatewayError, match="new idempotency key"):
        changed = plan_for_workload(workload_name="cpu-smoke-v1", workload_manifest=workload.model_dump(mode="json"),
            repository="Unjuno/gpu-control", source_sha="a" * 40, parameters={"value": "second"}, runtime_seconds=20,
            max_cost_usd="0.00", now=now, policy=local_policy)
        system.service.prepare_local(system.owner, changed, "stable-local-key", local_policy,
                                     evaluate_admission(changed, local_policy, now=now))
    fresh = system.service.prepare_local(system.owner, candidate, "another-local-key", local_policy, decision)
    assert fresh["id"] != first["id"]


def test_local_cpu_lane_rejects_unrevalidated_p4_selection_binding(system):
    workload = Workload(provider="local_cpu", image_digest="sha256:" + "c" * 64,
        execution_profile="smoke", requires_gpu=False, source_repository="Unjuno/gpu-control",
        source_sha="a" * 40, max_runtime_seconds=30, max_cost_usd="0.01",
        parameter_schema={"type": "object", "properties": {}, "additionalProperties": False})
    system.service.workloads["cpu-smoke-v1"] = workload
    now = int(system.clock())
    local_policy = policy(valid_until=now + 60)
    base = plan_for_workload(workload_name="cpu-smoke-v1",
        workload_manifest=workload.model_dump(mode="json"),
        repository="Unjuno/gpu-control", source_sha="a" * 40, parameters={},
        runtime_seconds=20, max_cost_usd="0.00", now=now, policy=local_policy)
    selected_plan = base.model_copy(update={
        "selection_binding": CandidateBinding(
            workload_fingerprint="sha256:" + "d" * 64,
            provider="local_cpu", resource_id="local-cpu",
            evidence_fingerprint="sha256:" + "e" * 64,
        ),
    })
    decision = evaluate_admission(selected_plan, local_policy, now=now)

    with pytest.raises(GatewayError) as error:
        system.service.prepare_local(system.owner, selected_plan,
            "bound-local-key-0001", local_policy, decision)

    assert error.value.code == "plan_changed"
    with system.store.engine.connect() as connection:
        assert connection.execute(select(runs.c.id)).all() == []
