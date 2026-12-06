from __future__ import annotations

from typing import Any, Mapping, Protocol

from ..execution import ApprovedExecutionPlan
from .runpod_contracts import PublishedImageEvidence, RunPodCompletionLaunch
from .runpod_errors import RunPodError
from .runpod_network_volume import RunPodNetworkVolumeEvidence
from .runpod_v2 import build_create_pod_payload, validate_created_pod


class CatalogPriceEvidence(Protocol):
    """Minimal price contract needed to bind a v2 Pod operation."""

    cloud: str

    def validate_against_plan(self, plan: ApprovedExecutionPlan) -> None: ...


def build_priced_create_pod_payload(
    plan: ApprovedExecutionPlan,
    image: PublishedImageEvidence,
    pricing: CatalogPriceEvidence,
    *,
    disk_gb: int = 20,
    completion: RunPodCompletionLaunch | None = None,
) -> dict[str, object]:
    """Build a REST v2 create body using the cloud bound to fresh price evidence."""

    pricing.validate_against_plan(plan)
    return build_create_pod_payload(
        plan,
        image,
        disk_gb=disk_gb,
        cloud=pricing.cloud,
        completion=completion,
    )


def validate_created_pod_with_pricing(
    plan: ApprovedExecutionPlan,
    image: PublishedImageEvidence,
    pricing: CatalogPriceEvidence,
    pod: Mapping[str, Any],
    *,
    completion: RunPodCompletionLaunch | None = None,
    expected_network_volume: RunPodNetworkVolumeEvidence | None = None,
) -> str:
    """Validate a REST v2 Pod against both the approved price and Pod contract."""

    pricing.validate_against_plan(plan)
    if pod.get("cloud") != pricing.cloud:
        raise RunPodError("RunPod create response cloud does not match approved catalog evidence")
    return validate_created_pod(
        plan,
        image,
        pod,
        completion=completion,
        expected_network_volume=expected_network_volume,
    )
