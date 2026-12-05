"""Local CPU policy admission contract tests."""

from decimal import Decimal
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select, update

from gpu_gateway.admission import evaluate_admission, load_local_cpu_policy, plan_for_workload
from gpu_gateway.workload_config import Workload
from gpu_gateway.contracts import (CandidateBinding, CostEvidence, PlanV2, plan_fingerprint, plan_payload)
from gpu_gateway.service import GatewayError, digest
from gpu_gateway.store import control, runs
from gpu_gateway.registry import ProviderRegistration
from gpu_gateway.worker import Worker
from local_admission_test_support import plan, policy


def test_zero_cap_local_cpu_only():
    decision = evaluate_admission(plan(), policy(), now=120)
    assert decision.allowed is True
    assert decision.approval_required is False
    assert decision.blocking_reason is None
    assert decision.valid_until == 180


def test_paid_provider_cannot_reuse_zero_cost_local_policy():
    paid = plan(provider="modal", cost_evidence=CostEvidence(
        classification="FREE", additional_cost_usd=Decimal("0"), reference="free",
        observed_at=100, expires_at=200))
    decision = evaluate_admission(paid, policy(), now=120)
    assert decision.allowed is False
    assert decision.blocking_reason == "PROVIDER_NOT_LOCAL_CPU"


def test_policy_revocation_and_expiry_block_admission():
    assert evaluate_admission(plan(), policy(enabled=False), now=120).blocking_reason == "POLICY_DISABLED"
    assert evaluate_admission(plan(), policy(), now=181).blocking_reason == "POLICY_EXPIRED"


def test_gpu_and_non_smoke_profiles_are_not_preapproved():
    gpu = plan(device_requirement={"kind": "gpu", "requires_gpu": True, "profile": "smoke"})
    high_impact = plan(device_requirement={"kind": "cpu", "requires_gpu": False, "profile": "training"})
    assert evaluate_admission(gpu, policy(), now=120).blocking_reason == "GPU_NOT_ALLOWED"
    assert evaluate_admission(high_impact, policy(), now=120).blocking_reason == "PROFILE_NOT_ALLOWED"


def test_cost_and_workload_must_match_explicit_free_policy():
    charged = plan(max_cost_usd=Decimal("0.01"))
    assert evaluate_admission(charged, policy(), now=120).blocking_reason == "NONZERO_COST_CAP"
    unknown_cost = plan(cost_evidence=CostEvidence(
        classification="UNKNOWN", additional_cost_usd=None, reference="", observed_at=None, expires_at=None))
    assert evaluate_admission(unknown_cost, policy(), now=120).blocking_reason == "COST_NOT_VERIFIED_FREE"
    other_workload = plan(workload="arbitrary")
    assert evaluate_admission(other_workload, policy(), now=120).blocking_reason == "WORKLOAD_NOT_ALLOWLISTED"


def test_admission_binds_policy_version_and_runtime_ceiling():
    mismatched = plan(authorization_policy_version="local-cpu-v0")
    too_long = plan(runtime_seconds=31)
    assert evaluate_admission(mismatched, policy(), now=120).blocking_reason == "POLICY_VERSION_MISMATCH"
    assert evaluate_admission(too_long, policy(), now=120).blocking_reason == "RUNTIME_LIMIT"


def test_malformed_policy_fails_closed():
    decision = evaluate_admission(plan(), {"enabled": True}, now=120)
    assert decision.allowed is False
    assert decision.blocking_reason == "INVALID_POLICY"


def test_local_cpu_policy_rejects_duplicate_json_fields(tmp_path):
    path = tmp_path / "policy.json"
    path.write_text('{"enabled":true,"enabled":false}', encoding="utf-8")

    with pytest.raises(ValueError, match="duplicate field: enabled"):
        load_local_cpu_policy(str(path))
