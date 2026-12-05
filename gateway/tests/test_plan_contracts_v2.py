import hashlib
import json
from decimal import Decimal

import pytest
from pydantic import ValidationError

from gpu_gateway.contracts import (
    CandidateBinding,
    CostEvidence,
    PlanV2,
    plan_fingerprint,
    plan_payload,
)
from contracts_v2_fixtures import plan_v2


def test_plan_v2_round_trips_through_json_storage():
    plan = plan_v2()
    restored = PlanV2.model_validate_json(plan.model_dump_json())
    assert restored == plan
    assert plan_fingerprint(restored) == plan_fingerprint(plan)


@pytest.mark.parametrize("amount", [Decimal("NaN"), Decimal("Infinity"), Decimal("-0.01")])
def test_plan_cost_fields_require_finite_nonnegative_values(amount):
    cost_evidence = {
        "classification": "PAID",
        "additional_cost_usd": amount,
        "reference": "test-price",
        "observed_at": 100,
        "expires_at": 200,
    }
    with pytest.raises(ValidationError):
        CostEvidence.model_validate(cost_evidence)

    plan = plan_v2().model_dump()
    plan["max_cost_usd"] = amount
    with pytest.raises(ValidationError):
        PlanV2.model_validate(plan)


def test_selection_binding_is_persisted_and_changes_the_approved_plan_fingerprint():
    base = plan_v2()
    binding = CandidateBinding(
        workload_fingerprint="sha256:" + "d" * 64,
        provider="modal",
        resource_id="gpu-a10-nyc-01",
        evidence_fingerprint="sha256:" + "e" * 64,
    )
    approved = base.model_copy(update={"provider": "modal", "selection_binding": binding})
    restored = PlanV2.model_validate_json(approved.model_dump_json())

    assert restored.selection_binding == binding
    assert plan_fingerprint(restored) != plan_fingerprint(base)
    assert plan_fingerprint(
        restored.model_copy(
            update={"selection_binding": binding.model_copy(update={"evidence_fingerprint": "sha256:" + "f" * 64})}
        )
    ) != plan_fingerprint(restored)


def test_selection_binding_requires_provider_match_and_strict_fields():
    with pytest.raises(ValidationError):
        CandidateBinding(
            workload_fingerprint="sha256:" + "d" * 64,
            provider="Modal",
            resource_id="gpu-a10-nyc-01",
            evidence_fingerprint="sha256:" + "e" * 64,
        )
    with pytest.raises(ValidationError):
        CandidateBinding(
            workload_fingerprint="sha256:" + "d" * 64,
            provider="modal",
            resource_id="gpu-a10-nyc-01",
            evidence_fingerprint="sha256:" + "e" * 64,
            quota_remaining="999",
        )

    data = plan_v2().model_dump()
    data["selection_binding"] = {
        "workload_fingerprint": "sha256:" + "d" * 64,
        "provider": "modal",
        "resource_id": "gpu-a10-nyc-01",
        "evidence_fingerprint": "sha256:" + "e" * 64,
    }
    with pytest.raises(ValidationError, match="provider does not match"):
        PlanV2.model_validate(data)


def test_legacy_plan_without_selection_binding_keeps_its_canonical_fingerprint():
    legacy_payload = plan_v2().model_dump(mode="json")
    legacy_payload.pop("selection_binding", None)
    canonical = json.dumps(
        legacy_payload, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()
    expected = hashlib.sha256(canonical).hexdigest()

    legacy_plan = PlanV2.model_validate_json(json.dumps(legacy_payload))
    assert plan_fingerprint(legacy_plan) == expected
    assert plan_payload(legacy_plan) == legacy_payload


@pytest.mark.parametrize("field,value", [
    ("source_sha", "A" * 40),
    ("max_cost_usd", Decimal("NaN")),
    ("max_cost_usd", Decimal("-0.01")),
    ("schema_version", 1),
])
def test_plan_rejects_noncanonical_or_invalid_identity(field, value):
    data = plan_v2().model_dump()
    data[field] = value
    with pytest.raises(ValidationError):
        PlanV2.model_validate(data)


def test_optional_plan_cost_fields_continue_to_allow_unknown_values():
    evidence = CostEvidence.model_validate({
        "classification": "UNKNOWN",
        "additional_cost_usd": None,
        "reference": "unavailable",
        "observed_at": None,
        "expires_at": None,
    })
    assert evidence.additional_cost_usd is None
