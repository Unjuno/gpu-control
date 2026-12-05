from __future__ import annotations

from decimal import Decimal

from gpu_control.execution import ApprovedExecutionPlan


DIGEST = "sha256:" + "a" * 64


def make_plan(**overrides) -> ApprovedExecutionPlan:  # type: ignore[no-untyped-def]
    values = {
        "provider": "runpod",
        "provider_resource_id": "NVIDIA GeForce RTX 4090",
        "target_repo": "example/model",
        "target_sha": "0123456789abcdef0123456789abcdef01234567",
        "dockerfile_path": "Dockerfile",
        "image_digest": DIGEST,
        "container_verification_reference": "actions-run:100/container",
        "gpu_profile": "cheap-24gb",
        "gpu_count": 1,
        "max_runtime_minutes": 15,
        "max_cost_usd": Decimal("0.20"),
        "verified_hourly_price_usd": Decimal("0.44"),
        "pricing_verification_reference": "runpod-v2-catalog:100",
        "pricing_verified_at_utc": "2026-08-22T16:00:00Z",
        "pricing_valid_until_utc": "2026-08-22T16:10:00Z",
        "worst_case_cost_usd": Decimal("0.11"),
        "authorization_reference": "workflow_dispatch:100",
    }
    values.update(overrides)
    plan = ApprovedExecutionPlan(**values)
    plan.validate_shape()
    return plan
