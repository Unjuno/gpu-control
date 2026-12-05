from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from gpu_control.execution import ApprovedExecutionPlan
from gpu_control.lifecycle import SubmissionReceipt, build_submission_receipt


def approved_runpod_plan() -> ApprovedExecutionPlan:
    return ApprovedExecutionPlan(
        provider="runpod",
        provider_resource_id="synthetic-offer-3090",
        target_repo="example/model",
        target_sha="0123456789abcdef0123456789abcdef01234567",
        dockerfile_path="Dockerfile",
        image_digest="sha256:" + "a" * 64,
        container_verification_reference="actions-run:100/container",
        gpu_profile="cheap-24gb",
        gpu_count=1,
        max_runtime_minutes=15,
        max_cost_usd=Decimal("0.10"),
        verified_hourly_price_usd=Decimal("0.34"),
        pricing_verification_reference="pricing-check:100",
        pricing_verified_at_utc="2026-08-22T15:55:00Z",
        pricing_valid_until_utc="2026-08-22T16:05:00Z",
        worst_case_cost_usd=Decimal("0.09"),
        authorization_reference="workflow_dispatch:100",
    )


def approved_runpod_receipt() -> SubmissionReceipt:
    return build_submission_receipt(
        approved_runpod_plan(),
        provider_job_id="job-123",
        submitted_at_utc=datetime(2026, 8, 22, 16, 0, tzinfo=timezone.utc),
    )
