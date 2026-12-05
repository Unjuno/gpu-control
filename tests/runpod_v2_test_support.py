from __future__ import annotations

from decimal import Decimal
from urllib.error import URLError

from gpu_control.completion import CompletionChallenge, execution_name_for
from gpu_control.execution import ApprovedExecutionPlan
from gpu_control.providers.runpod_contracts import (
    PublishedImageEvidence,
    RunPodCompletionLaunch,
)
from gpu_control.providers.runpod_network_volume import RunPodNetworkVolumeEvidence


DIGEST = "sha256:" + "a" * 64
TEST_COMPLETION_SECRET = bytes(range(32))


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


def published_image_for_plan(value: ApprovedExecutionPlan) -> PublishedImageEvidence:
    return PublishedImageEvidence(
        plan_fingerprint=value.fingerprint(),
        image_reference=f"ghcr.io/example/model@{DIGEST}",
        image_digest=DIGEST,
        verification_reference="registry-publish:100",
    )


def completion_launch_v3(value: ApprovedExecutionPlan) -> RunPodCompletionLaunch:
    nonce = "b" * 64
    return RunPodCompletionLaunch(
        challenge=CompletionChallenge(
            key_id="paid-runpod-v3",
            nonce=nonce,
            plan_fingerprint=value.fingerprint(),
            execution_name=execution_name_for(value.fingerprint(), nonce),
            source_sha=value.target_sha,
            image_digest=value.image_digest,
        ),
        secret_key=TEST_COMPLETION_SECRET,
    )


def completion_launch_v2(value: ApprovedExecutionPlan) -> RunPodCompletionLaunch:
    nonce = "b" * 64
    return RunPodCompletionLaunch(
        challenge=CompletionChallenge(
            key_id="paid-runpod-v2",
            nonce=nonce,
            plan_fingerprint=value.fingerprint(),
            execution_name=execution_name_for(value.fingerprint(), nonce),
            source_sha=value.target_sha,
            image_digest=value.image_digest,
        ),
        secret_key=TEST_COMPLETION_SECRET,
    )


def network_volume_evidence() -> RunPodNetworkVolumeEvidence:
    return RunPodNetworkVolumeEvidence(
        network_volume_id="volume-123",
        data_center_id="US-KS-2",
        verification_reference="runpod-volume:test",
    )


def unavailable_s3_transport(*_args, **_kwargs):  # type: ignore[no-untyped-def]
    raise URLError("offline test transport")
