import json
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from gpu_gateway.contracts import (
    PlanV2,
    ResultV2,
    plan_fingerprint,
    validate_candidate_gpu_success,
    validate_result_binding,
)
from contracts_v2_fixtures import plan_v2, result_v2


def test_v2_plan_fingerprint_and_result_identity_are_stable():
    plan = plan_v2()
    fingerprint = plan_fingerprint(plan)
    assert fingerprint == plan_fingerprint(plan_v2())
    validate_result_binding(plan, fingerprint, result_v2(plan, fingerprint))


def test_result_v2_matches_shared_worker_fixed_width_hex_vectors():
    vectors_path = (
        Path(__file__).resolve().parents[2]
        / "sites"
        / "gpu-control-sites"
        / "contracts"
        / "lowercase-hex-vectors.json"
    )
    vectors = json.loads(vectors_path.read_text(encoding="utf-8"))
    field_by_vector = {
        "run-id-16-bytes": "run_id",
        "commit-sha-20-bytes": "source_sha",
        "sha256-32-bytes": "plan_fingerprint",
    }
    plan = plan_v2()
    base = result_v2(plan, plan_fingerprint(plan)).model_dump()

    for vector in vectors:
        field = field_by_vector[vector["name"]]
        for value in vector["valid"]:
            ResultV2.model_validate({**base, field: value})
        for value in vector["invalid"]:
            with pytest.raises(ValidationError):
                ResultV2.model_validate({**base, field: value})


def test_result_preserves_smoke_checks_and_checksum():
    plan = plan_v2()
    result = result_v2(plan, plan_fingerprint(plan)).model_dump()
    result["checks"] = ["iterations_completed", "checksum_verified"]
    result["checksum"] = "d" * 64
    validated = ResultV2.model_validate(result)
    assert validated.checks == result["checks"]
    assert validated.checksum == result["checksum"]


def test_result_checks_are_bounded_ascii_tokens():
    plan = plan_v2()
    result = result_v2(plan, plan_fingerprint(plan)).model_dump()
    result["checks"] = ["x" * 65]
    with pytest.raises(ValidationError):
        ResultV2.model_validate(result)


def test_candidate_gpu_success_requires_device_and_resource_verification():
    plan = plan_v2()
    result = result_v2(plan, plan_fingerprint(plan))
    with pytest.raises(ValueError, match="verified GPU and cleanup evidence"):
        validate_candidate_gpu_success(result)

    verified = result.model_copy(update={
        "gpu_used": True,
        "device": "NVIDIA A10",
        "checks": ["candidate_resource_verified", "device_identity_verified"],
    })
    validate_candidate_gpu_success(verified)
    with pytest.raises(ValueError, match="cleanup evidence"):
        validate_candidate_gpu_success(verified.model_copy(update={"cleanup_state": "unknown"}))


@pytest.mark.parametrize("amount", [Decimal("NaN"), Decimal("Infinity"), Decimal("-0.01")])
def test_result_cost_fields_require_finite_nonnegative_values(amount):
    plan = plan_v2()
    result = result_v2(plan, plan_fingerprint(plan)).model_dump()
    result["known_cost_usd"] = amount
    with pytest.raises(ValidationError):
        ResultV2.model_validate(result)


def test_optional_result_cost_continues_to_allow_unknown_value():
    plan = plan_v2()
    result = result_v2(plan, plan_fingerprint(plan)).model_dump()
    result["known_cost_usd"] = None
    restored = ResultV2.model_validate(result)
    assert restored.known_cost_usd is None


@pytest.mark.parametrize("metrics", [{"loss": float("nan")}, {"loss": True}, {"日本語": 1}])
def test_result_rejects_nonfinite_boolean_or_non_ascii_metrics(metrics):
    plan = plan_v2()
    data = result_v2(plan, plan_fingerprint(plan)).model_dump()
    data["metrics"] = metrics
    with pytest.raises(ValidationError):
        ResultV2.model_validate(data)


def test_result_cannot_claim_different_source_or_fingerprint():
    plan = plan_v2()
    fingerprint = plan_fingerprint(plan)
    for result in (
        result_v2(plan, fingerprint).model_copy(update={"source_sha": "e" * 40}),
        result_v2(plan, "f" * 64),
        result_v2(plan, fingerprint).model_copy(update={"image_digest": "sha256:" + "e" * 64}),
        result_v2(plan, fingerprint).model_copy(update={"image_digest": None}),
    ):
        with pytest.raises(ValueError, match="does not match"):
            validate_result_binding(plan, fingerprint, result)


def test_result_provider_and_image_are_bound_for_non_cpu_plans():
    plan = plan_v2().model_copy(update={"provider": "modal"})
    fingerprint = plan_fingerprint(plan)
    result = result_v2(plan, fingerprint).model_copy(update={"provider": "modal"})
    validate_result_binding(plan, fingerprint, result)

    for changes in (
        {"provider": "runpod"},
        {"image_digest": "sha256:" + "e" * 64},
        {"image_digest": None},
    ):
        with pytest.raises(ValueError, match="does not match"):
            validate_result_binding(plan, fingerprint, result.model_copy(update=changes))


def test_unknown_result_fields_are_rejected():
    plan = plan_v2()
    data = result_v2(plan, plan_fingerprint(plan)).model_dump()
    data["provider_secret"] = "must-not-be-serialized"
    with pytest.raises(ValidationError):
        ResultV2.model_validate(data)
