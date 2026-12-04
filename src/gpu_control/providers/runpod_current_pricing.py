from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
import hashlib
import json
from typing import Any, Mapping

from ..execution import ApprovedExecutionPlan
from ..validation import WorkloadRequest
from .runpod_network_volume import RunPodNetworkVolumeEvidence
from .runpod_pricing import RunPodCatalogPricingEvidence
from .runpod_time import format_utc, parse_utc, require_utc
from .runpod_v2 import RunPodV2HttpClient
from .runpod_errors import RunPodError
from .runpod_catalog_offer import select_runpod_catalog_offer


RUNPOD_PRICING_CONTRACT_REVISION = "runpod-v2-catalog-openapi-2026-10-26"
_MAX_EVIDENCE_TTL_SECONDS = 300


def _parse_utc(value: str, field: str) -> datetime:
    return parse_utc(
        value,
        field,
        empty_message="{field} must be a non-empty trimmed UTC timestamp",
        whitespace_message="{field} must be a non-empty trimmed UTC timestamp",
        invalid_message="{field} must be ISO 8601",
    )


def _evidence_digest(
    *,
    gpu_profile: str,
    gpu_type_id: str,
    data_center_id: str,
    memory_gb: int,
    hourly_price_usd: Decimal,
    stock_status: str,
    verified_at_utc: str,
    valid_until_utc: str,
    contract_revision: str,
) -> str:
    normalized = {
        "contract_revision": contract_revision,
        "data_center_id": data_center_id,
        "gpu_profile": gpu_profile,
        "gpu_type_id": gpu_type_id,
        "hourly_price_usd": format(hourly_price_usd, "f"),
        "memory_gb": memory_gb,
        "stock_status": stock_status,
        "valid_until_utc": valid_until_utc,
        "verified_at_utc": verified_at_utc,
    }
    return hashlib.sha256(
        json.dumps(normalized, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


@dataclass(frozen=True)
class RunPodCurrentPricingEvidence:
    """Short-lived price and exact-datacenter availability evidence for one GPU."""

    gpu_profile: str
    gpu_type_id: str
    data_center_id: str
    memory_gb: int
    hourly_price_usd: Decimal
    stock_status: str
    verification_reference: str
    verified_at_utc: str
    valid_until_utc: str
    contract_revision: str = RUNPOD_PRICING_CONTRACT_REVISION
    schema_version: int = 1

    def validate_shape(self) -> None:
        if self.schema_version != 1:
            raise RunPodError("unsupported current RunPod pricing evidence schema_version")
        if not isinstance(self.gpu_profile, str) or not self.gpu_profile.strip() or self.gpu_profile != self.gpu_profile.strip():
            raise RunPodError("current RunPod pricing gpu_profile is invalid")
        if not isinstance(self.gpu_type_id, str) or not self.gpu_type_id.strip() or self.gpu_type_id != self.gpu_type_id.strip():
            raise RunPodError("current RunPod pricing gpu_type_id is invalid")
        if not isinstance(self.data_center_id, str) or not self.data_center_id.strip() or self.data_center_id != self.data_center_id.strip():
            raise RunPodError("current RunPod pricing data_center_id is invalid")
        if isinstance(self.memory_gb, bool) or not isinstance(self.memory_gb, int) or self.memory_gb <= 0:
            raise RunPodError("current RunPod pricing memory_gb must be a positive integer")
        if not isinstance(self.hourly_price_usd, Decimal) or not self.hourly_price_usd.is_finite() or self.hourly_price_usd <= 0:
            raise RunPodError("current RunPod pricing hourly_price_usd must be a finite positive Decimal")
        if self.stock_status != "HIGH":
            raise RunPodError("current RunPod pricing requires HIGH stock in the exact datacenter")
        if self.contract_revision != RUNPOD_PRICING_CONTRACT_REVISION:
            raise RunPodError("current RunPod pricing contract revision is not the pinned reviewed contract")
        checked = _parse_utc(self.verified_at_utc, "verified_at_utc")
        valid_until = _parse_utc(self.valid_until_utc, "valid_until_utc")
        if valid_until <= checked:
            raise RunPodError("current RunPod pricing validity window is invalid")
        if valid_until - checked > timedelta(seconds=_MAX_EVIDENCE_TTL_SECONDS):
            raise RunPodError("current RunPod pricing evidence TTL exceeds 300 seconds")
        expected = "runpod-v2-catalog-pricing:sha256:" + _evidence_digest(
            gpu_profile=self.gpu_profile,
            gpu_type_id=self.gpu_type_id,
            data_center_id=self.data_center_id,
            memory_gb=self.memory_gb,
            hourly_price_usd=self.hourly_price_usd,
            stock_status=self.stock_status,
            verified_at_utc=self.verified_at_utc,
            valid_until_utc=self.valid_until_utc,
            contract_revision=self.contract_revision,
        )
        if self.verification_reference != expected:
            raise RunPodError("current RunPod pricing verification_reference does not match evidence contents")

    def to_catalog_evidence(self) -> RunPodCatalogPricingEvidence:
        self.validate_shape()
        return RunPodCatalogPricingEvidence(
            gpu_profile=self.gpu_profile,
            gpu_type_id=self.gpu_type_id,
            cloud="SECURE",
            memory_gb=self.memory_gb,
            hourly_price_usd=self.hourly_price_usd,
            availability="HIGH",
            verification_reference=self.verification_reference,
            verified_at_utc=self.verified_at_utc,
            valid_until_utc=self.valid_until_utc,
        )

    def validate_against_plan(
        self,
        plan: ApprovedExecutionPlan,
        *,
        network_volume: RunPodNetworkVolumeEvidence,
        now_utc: datetime,
    ) -> None:
        self.validate_shape()
        plan.validate_shape()
        network_volume.validate_shape()
        now = require_utc(now_utc, "now_utc")
        valid_until = _parse_utc(self.valid_until_utc, "valid_until_utc")
        verified_at = _parse_utc(self.verified_at_utc, "verified_at_utc")
        if now < verified_at:
            raise RunPodError("current RunPod pricing evidence is newer than execution time")
        if now >= valid_until:
            raise RunPodError("current RunPod pricing evidence expired before provider submission")
        if plan.provider != "runpod":
            raise RunPodError("current RunPod pricing evidence requires a runpod plan")
        if self.gpu_profile != plan.gpu_profile:
            raise RunPodError("current RunPod pricing gpu_profile does not match approved plan")
        if self.gpu_type_id != plan.provider_resource_id:
            raise RunPodError("current RunPod pricing GPU does not match approved plan")
        if self.hourly_price_usd != plan.verified_hourly_price_usd:
            raise RunPodError("current RunPod price does not match approved plan")
        if self.verification_reference != plan.pricing_verification_reference:
            raise RunPodError("current RunPod pricing reference does not match approved plan")
        if self.verified_at_utc != plan.pricing_verified_at_utc or self.valid_until_utc != plan.pricing_valid_until_utc:
            raise RunPodError("current RunPod pricing validity does not match approved plan")
        if self.data_center_id != network_volume.data_center_id:
            raise RunPodError("current RunPod pricing datacenter does not match trusted network volume")


class RunPodPricingCatalogClient:
    """Read current Pod GPU price and availability from the fixed REST v2 catalog."""

    def __init__(self, api_key: str, *, timeout: float = 10.0, opener: Any = None) -> None:
        self._client = RunPodV2HttpClient(api_key, timeout=timeout, opener=opener)

    def catalog(self, *, cloud: str = "SECURE", count: int = 1) -> dict[str, Any]:
        return self._client.list_gpu_types(cloud=cloud, count=count)


def build_current_pricing_evidence(
    catalog: Mapping[str, Any],
    request: WorkloadRequest,
    effective_policy: Mapping[str, Any],
    network_volume: RunPodNetworkVolumeEvidence,
    *,
    gpu_type_id: str,
    verified_at_utc: datetime,
    validity_seconds: int = 120,
) -> RunPodCurrentPricingEvidence:
    """Bind v2 catalog price and exact Network Volume datacenter stock into evidence."""

    network_volume.validate_shape()
    checked = require_utc(verified_at_utc, "verified_at_utc")
    if isinstance(validity_seconds, bool) or not isinstance(validity_seconds, int) or not 1 <= validity_seconds <= _MAX_EVIDENCE_TTL_SECONDS:
        raise RunPodError("validity_seconds must be between 1 and 300")
    if not isinstance(gpu_type_id, str) or not gpu_type_id.strip() or gpu_type_id != gpu_type_id.strip():
        raise RunPodError("gpu_type_id is invalid")

    offer = select_runpod_catalog_offer(
        catalog,
        request,
        effective_policy,
        gpu_type_id=gpu_type_id,
        cloud="SECURE",
        capacity_error_message="current RunPod GPU has no one-GPU Secure Cloud capacity",
    )
    dc_matches = [
        item for item in offer.data_centers if item.get("id") == network_volume.data_center_id
    ]
    if len(dc_matches) != 1:
        raise RunPodError("current RunPod datacenter response must contain the exact Network Volume datacenter once")
    raw_stock = dc_matches[0].get("availability")
    if not isinstance(raw_stock, str) or raw_stock.strip().upper() != "HIGH":
        raise RunPodError("current RunPod exact datacenter does not have HIGH stock")

    verified = format_utc(checked, "verified_at_utc")
    valid_until = format_utc(
        checked + timedelta(seconds=validity_seconds),
        "verified_at_utc",
    )
    digest = _evidence_digest(
        gpu_profile=request.gpu_profile,
        gpu_type_id=gpu_type_id,
        data_center_id=network_volume.data_center_id,
        memory_gb=offer.memory_gb,
        hourly_price_usd=offer.hourly_price_usd,
        stock_status="HIGH",
        verified_at_utc=verified,
        valid_until_utc=valid_until,
        contract_revision=RUNPOD_PRICING_CONTRACT_REVISION,
    )
    evidence = RunPodCurrentPricingEvidence(
        gpu_profile=request.gpu_profile,
        gpu_type_id=gpu_type_id,
        data_center_id=network_volume.data_center_id,
        memory_gb=offer.memory_gb,
        hourly_price_usd=offer.hourly_price_usd,
        stock_status="HIGH",
        verification_reference=f"runpod-v2-catalog-pricing:sha256:{digest}",
        verified_at_utc=verified,
        valid_until_utc=valid_until,
    )
    evidence.validate_shape()
    return evidence
