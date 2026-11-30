"""Shared validated plan and policy builders for local admission tests."""

from decimal import Decimal

from gpu_gateway.contracts import CostEvidence, PlanV2


def plan(**overrides):
    value = {
        "schema_version": 2,
        "repository": "Unjuno/gpu-control",
        "source_sha": "a" * 40,
        "workload": "cpu-smoke-v1",
        "workload_manifest_digest": "b" * 64,
        "image_digest": "sha256:" + "c" * 64,
        "parameters": {},
        "provider": "local_cpu",
        "device_requirement": {"kind": "cpu", "requires_gpu": False, "profile": "smoke"},
        "runtime_seconds": 20,
        "max_cost_usd": Decimal("0"),
        "cost_evidence": CostEvidence(
            classification="LOCAL", additional_cost_usd=Decimal("0"),
            reference="operator-confirmed-no-provider-charge", observed_at=100,
            expires_at=200,
        ),
        "authorization_policy_version": "local-cpu-v1",
    }
    value.update(overrides)
    return PlanV2.model_validate(value)


def policy(**overrides):
    value = {
        "version": "local-cpu-v1",
        "enabled": True,
        "valid_until": 180,
        "workloads": ["cpu-smoke-v1"],
        "max_runtime_seconds": 30,
        "max_cost_usd": "0.00",
        "allowed_profiles": ["smoke"],
    }
    value.update(overrides)
    return value
