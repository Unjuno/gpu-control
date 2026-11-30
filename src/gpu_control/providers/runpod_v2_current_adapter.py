from __future__ import annotations

from dataclasses import dataclass
from ..execution import ApprovedExecutionPlan
from .runpod_current_pricing import RunPodCurrentPricingEvidence
from .runpod_pricing import RunPodCatalogPricingEvidence
from .runpod_inventory_probe import RunPodInventoryProbe, RunPodOccupancyProbe
from .runpod_adapter import RunPodAdapter, RunPodAdapterError
from .runpod_v2 import RunPodV2HttpClient
from .runpod_errors import RunPodError


RunPodV2CurrentAdapterError = RunPodAdapterError
RunPodV2OccupancyProbe = RunPodOccupancyProbe
RunPodV2InventoryProbe = RunPodInventoryProbe


@dataclass(frozen=True)
class RunPodV2CurrentAdapter(RunPodAdapter):
    """Canonical v2 adapter requiring current price and exact volume-DC stock proof."""

    client: RunPodV2HttpClient
    current_pricing: RunPodCurrentPricingEvidence | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.current_pricing is None:
            raise RunPodV2CurrentAdapterError("RunPod v2 adapter requires current catalog pricing evidence")
        if self.network_volume is None:
            raise RunPodV2CurrentAdapterError(
                "RunPod v2 paid-canary adapter requires trusted network-volume evidence"
            )
        try:
            self.current_pricing.validate_against_plan(
                self.approved_plan,
                network_volume=self.network_volume,
                now_utc=self.clock(),
            )
            if self.catalog_pricing != self.current_pricing.to_catalog_evidence():
                raise RunPodError("catalog pricing does not match exact current v2 evidence")
        except (RunPodError, ValueError) as exc:
            raise RunPodV2CurrentAdapterError(str(exc)) from exc

    def _require_plan_identity(self, plan: ApprovedExecutionPlan, *, now_utc: datetime | None = None) -> None:
        super()._require_plan_identity(plan, now_utc=now_utc)
        assert self.current_pricing is not None
        assert self.network_volume is not None
        try:
            self.current_pricing.validate_against_plan(
                plan,
                network_volume=self.network_volume,
                now_utc=self.clock() if now_utc is None else now_utc,
            )
        except (RunPodError, ValueError) as exc:
            raise RunPodV2CurrentAdapterError(str(exc)) from exc
