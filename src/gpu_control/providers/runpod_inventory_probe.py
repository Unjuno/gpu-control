from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Mapping, Protocol

from ..execution import ApprovedExecutionPlan
from ..object_contracts import require_mapping
from .runpod_clock import utc_now
from .runpod_errors import RunPodError
from .runpod_occupancy import RunPodAccountOccupancyEvidence, build_account_occupancy_evidence
from .runpod_reconciliation import RunPodPodInventoryEvidence, build_pod_inventory_evidence


class RunPodInventoryClient(Protocol):
    """Versioned RunPod client that returns the normalized complete inventory."""

    def list_pods(self) -> Mapping[str, Any]: ...


def _list_pods(client: RunPodInventoryClient) -> Mapping[str, Any]:
    inventory = require_mapping(
        client.list_pods(), "RunPod List Pods response", error_type=RunPodError
    )
    if not isinstance(inventory.get("pods"), list):
        raise RunPodError("RunPod List Pods response is missing pods")
    return inventory


@dataclass(frozen=True)
class RunPodOccupancyProbe:
    """Build short-lived account occupancy evidence from a complete Pod list."""

    client: RunPodInventoryClient
    clock: Callable[[], datetime] = utc_now
    ttl_seconds: int = 30

    def __call__(self, plan: ApprovedExecutionPlan) -> RunPodAccountOccupancyEvidence:
        inventory = _list_pods(self.client)
        return build_account_occupancy_evidence(
            plan,
            inventory["pods"],
            checked_at_utc=self.clock(),
            ttl_seconds=self.ttl_seconds,
        )


@dataclass(frozen=True)
class RunPodInventoryProbe:
    """Build bounded reconciliation evidence from a complete Pod list."""

    client: RunPodInventoryClient
    clock: Callable[[], datetime] = utc_now
    ttl_seconds: int = 30

    def __call__(self, plan: ApprovedExecutionPlan) -> RunPodPodInventoryEvidence:
        return build_pod_inventory_evidence(
            plan,
            _list_pods(self.client),
            checked_at_utc=self.clock(),
            ttl_seconds=self.ttl_seconds,
        )
