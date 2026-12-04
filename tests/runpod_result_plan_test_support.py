"""Canonical RunPod plan fixture shared by result-capture contract tests."""

from decimal import Decimal

from gpu_control.execution import ApprovedExecutionPlan


def provider_result_plan() -> ApprovedExecutionPlan:
    """Build the fixed valid plan used by result finalization tests."""
    value = ApprovedExecutionPlan(
        provider="runpod",
        provider_resource_id="synthetic-offer-3090",
        target_repo="example/model",
        target_sha="d" * 40,
        dockerfile_path="Dockerfile",
        image_digest="sha256:" + "a" * 64,
        container_verification_reference="container:1",
        gpu_profile="cheap-24gb",
        gpu_count=1,
        max_runtime_minutes=10,
        max_cost_usd=Decimal("0.10"),
        verified_hourly_price_usd=Decimal("0.30"),
        pricing_verification_reference="pricing:1",
        pricing_verified_at_utc="2026-08-27T23:59:00Z",
        pricing_valid_until_utc="2026-08-28T00:04:00Z",
        worst_case_cost_usd=Decimal("0.05"),
        authorization_reference="human:1",
    )
    value.validate_shape()
    return value
