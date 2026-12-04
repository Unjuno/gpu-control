from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
import hashlib
import json
from typing import Any, Mapping, TYPE_CHECKING

from ..execution import ApprovedExecutionPlan
from ..pricing import PricingVerificationResult
from ..validation import WorkloadRequest
from .runpod_catalog_offer import select_runpod_catalog_offer
from .runpod_time import format_utc, parse_utc
from .runpod_errors import RunPodError

if TYPE_CHECKING:
    from .runpod_contracts import PublishedImageEvidence, RunPodCompletionLaunch
    from .runpod_network_volume import RunPodNetworkVolumeEvidence


_ALLOWED_CLOUDS = {"SECURE", "COMMUNITY"}
_MAX_EVIDENCE_TTL_SECONDS = 300


@dataclass(frozen=True)
class RunPodCatalogPricingEvidence:
    """Normalized pricing/availability evidence from one RunPod v2 catalog row."""

    gpu_profile: str
    gpu_type_id: str
    cloud: str
    memory_gb: int
    hourly_price_usd: Decimal
    availability: str
    verification_reference: str
    verified_at_utc: str
    valid_until_utc: str
    schema_version: int = 1

    def to_pricing_result(self) -> PricingVerificationResult:
        self.validate_shape()
        return PricingVerificationResult(
            provider="runpod",
            gpu_profile=self.gpu_profile,
            provider_resource_id=self.gpu_type_id,
            hourly_price_usd=self.hourly_price_usd,
            verification_reference=self.verification_reference,
            verified_at_utc=self.verified_at_utc,
            valid_until_utc=self.valid_until_utc,
            price_verified=True,
            availability_verified=True,
        )

    def validate_shape(self) -> None:
        if self.schema_version != 1:
            raise RunPodError("unsupported RunPod catalog pricing evidence schema_version")
        if not isinstance(self.gpu_profile, str) or not self.gpu_profile.strip():
            raise RunPodError("RunPod catalog gpu_profile is required")
        if not isinstance(self.gpu_type_id, str) or not self.gpu_type_id.strip():
            raise RunPodError("RunPod catalog gpu_type_id is required")
        if self.cloud not in _ALLOWED_CLOUDS:
            raise RunPodError("RunPod catalog cloud must be SECURE or COMMUNITY")
        if isinstance(self.memory_gb, bool) or not isinstance(self.memory_gb, int) or self.memory_gb <= 0:
            raise RunPodError("RunPod catalog memory_gb must be a positive integer")
        if not isinstance(self.hourly_price_usd, Decimal) or not self.hourly_price_usd.is_finite() or self.hourly_price_usd <= 0:
            raise RunPodError("RunPod catalog hourly_price_usd must be a finite positive Decimal")
        if self.availability != "HIGH":
            raise RunPodError("RunPod MVP requires HIGH catalog availability")
        if not isinstance(self.verification_reference, str) or not self.verification_reference.strip():
            raise RunPodError("RunPod catalog verification_reference is required")
        verified_at = _parse_utc(self.verified_at_utc, "verified_at_utc")
        valid_until = _parse_utc(self.valid_until_utc, "valid_until_utc")
        if valid_until <= verified_at:
            raise RunPodError("RunPod catalog valid_until_utc must be after verified_at_utc")
        if valid_until - verified_at > timedelta(seconds=_MAX_EVIDENCE_TTL_SECONDS):
            raise RunPodError("RunPod catalog pricing evidence TTL exceeds 300 seconds")

    def validate_against_plan(self, plan: ApprovedExecutionPlan) -> None:
        self.validate_shape()
        plan.validate_shape()
        if plan.provider != "runpod":
            raise RunPodError("RunPod catalog evidence requires a runpod approved plan")
        if self.gpu_profile != plan.gpu_profile:
            raise RunPodError("RunPod catalog gpu_profile does not match approved plan")
        if self.gpu_type_id != plan.provider_resource_id:
            raise RunPodError("RunPod catalog GPU type does not match approved plan")
        if self.hourly_price_usd != plan.verified_hourly_price_usd:
            raise RunPodError("RunPod catalog price does not match approved plan")
        if self.verification_reference != plan.pricing_verification_reference:
            raise RunPodError("RunPod catalog verification reference does not match approved plan")
        if self.verified_at_utc != plan.pricing_verified_at_utc:
            raise RunPodError("RunPod catalog verified_at does not match approved plan")
        if self.valid_until_utc != plan.pricing_valid_until_utc:
            raise RunPodError("RunPod catalog validity window does not match approved plan")

    def validate_fresh(self, *, now_utc: datetime) -> None:
        self.validate_shape()
        now = _parse_utc(format_utc(now_utc, "verified_at_utc"), "now_utc")
        valid_until = _parse_utc(self.valid_until_utc, "valid_until_utc")
        if now >= valid_until:
            raise RunPodError("RunPod catalog pricing evidence expired before provider submission")


def _parse_utc(value: str, field: str) -> datetime:
    return parse_utc(
        value,
        field,
        empty_message="{field} is required",
        whitespace_message=None,
        invalid_message="{field} must be an ISO 8601 timestamp",
    )


def build_catalog_pricing_evidence(
    catalog: Mapping[str, Any],
    request: WorkloadRequest,
    effective_policy: Mapping[str, Any],
    *,
    gpu_type_id: str,
    cloud: str,
    verified_at_utc: datetime,
    validity_seconds: int = 120,
) -> RunPodCatalogPricingEvidence:
    """Normalize one exact v2 catalog GPU row into short-lived pricing evidence."""

    if isinstance(validity_seconds, bool) or not isinstance(validity_seconds, int) or not 1 <= validity_seconds <= _MAX_EVIDENCE_TTL_SECONDS:
        raise RunPodError("validity_seconds must be between 1 and 300")
    offer = select_runpod_catalog_offer(
        catalog, request, effective_policy, gpu_type_id=gpu_type_id, cloud=cloud
    )
    if offer.availability != "HIGH":
        raise RunPodError("RunPod MVP requires HIGH catalog availability")
    if not any(item.get("availability") == "HIGH" for item in offer.data_centers):
        raise RunPodError("RunPod GPU has no HIGH-availability data center")

    verified_at = format_utc(verified_at_utc, "verified_at_utc")
    valid_until = format_utc(
        verified_at_utc + timedelta(seconds=validity_seconds),
        "verified_at_utc",
    )
    normalized = {
        "gpu_profile": request.gpu_profile,
        "gpu_type_id": gpu_type_id,
        "cloud": cloud,
        "memory_gb": offer.memory_gb,
        "hourly_price_usd": format(offer.hourly_price_usd, "f"),
        "availability": "HIGH",
        "verified_at_utc": verified_at,
        "valid_until_utc": valid_until,
    }
    digest = hashlib.sha256(
        json.dumps(normalized, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    evidence = RunPodCatalogPricingEvidence(
        gpu_profile=request.gpu_profile,
        gpu_type_id=gpu_type_id,
        cloud=offer.cloud,
        memory_gb=offer.memory_gb,
        hourly_price_usd=offer.hourly_price_usd,
        availability="HIGH",
        verification_reference=f"runpod-v2-catalog:sha256:{digest}",
        verified_at_utc=verified_at,
        valid_until_utc=valid_until,
    )
    evidence.validate_shape()
    return evidence


def build_priced_create_pod_payload(
    plan: ApprovedExecutionPlan,
    image: PublishedImageEvidence,
    pricing: RunPodCatalogPricingEvidence,
    *,
    disk_gb: int = 20,
    completion: RunPodCompletionLaunch | None = None,
) -> dict[str, object]:
    """Compatibility entry point for the REST v2 priced-payload operation."""
    from .runpod_v2_pricing import build_priced_create_pod_payload as build

    return build(plan, image, pricing, disk_gb=disk_gb, completion=completion)


def validate_created_pod_with_pricing(
    plan: ApprovedExecutionPlan,
    image: PublishedImageEvidence,
    pricing: RunPodCatalogPricingEvidence,
    pod: Mapping[str, Any],
    *,
    completion: RunPodCompletionLaunch | None = None,
    expected_network_volume: RunPodNetworkVolumeEvidence | None = None,
) -> str:
    """Compatibility entry point for REST v2 priced-response validation."""
    from .runpod_v2_pricing import validate_created_pod_with_pricing as validate

    return validate(
        plan,
        image,
        pricing,
        pod,
        completion=completion,
        expected_network_volume=expected_network_volume,
    )
