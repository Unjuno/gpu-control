from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping

from ..canonical_json import sha256_digest
from ..execution import ApprovedExecutionPlan
from ..object_contracts import require_schema_version
from .runpod_time import format_utc, parse_utc, require_utc
from .runpod_errors import RunPodError
from .runpod_inventory_evidence import (
    MAX_RUNPOD_INVENTORY_EVIDENCE_TTL_SECONDS,
    validate_inventory_evidence_ttl_seconds,
)


_TERMINATED = "TERMINATED"


@dataclass(frozen=True)
class RunPodAccountOccupancyEvidence:
    """Short-lived account-wide Pod occupancy evidence.

    Only TERMINATED Pods are considered released. EXITED, ERROR, provisioning,
    running, and unknown/future states remain busy until they are explicitly
    terminated. This is intentionally stricter than a workload-success model.
    """

    plan_fingerprint: str
    active_pod_ids: tuple[str, ...]
    checked_at_utc: str
    valid_until_utc: str
    verification_reference: str
    schema_version: int = 1

    def _validate_common(self, plan: ApprovedExecutionPlan, *, now_utc: datetime) -> None:
        plan.validate_shape()
        require_schema_version(self.schema_version, 1, "RunPod occupancy evidence", error_type=RunPodError)
        if self.plan_fingerprint != plan.fingerprint():
            raise RunPodError("RunPod occupancy evidence does not match approved plan fingerprint")
        if not self.verification_reference.strip():
            raise RunPodError("RunPod occupancy verification_reference is required")
        checked = parse_utc(
            self.checked_at_utc,
            "checked_at_utc",
            empty_message="RunPod occupancy timestamps must be ISO 8601",
            whitespace_message=None,
            invalid_message="RunPod occupancy timestamps must be ISO 8601",
        )
        valid_until = parse_utc(
            self.valid_until_utc,
            "valid_until_utc",
            empty_message="RunPod occupancy timestamps must be ISO 8601",
            whitespace_message=None,
            invalid_message="RunPod occupancy timestamps must be ISO 8601",
        )
        now = require_utc(now_utc, "now_utc")
        if valid_until <= checked:
            raise RunPodError("RunPod occupancy validity window is invalid")
        if (valid_until - checked).total_seconds() > MAX_RUNPOD_INVENTORY_EVIDENCE_TTL_SECONDS:
            raise RunPodError("RunPod occupancy evidence may be valid for at most 60 seconds")
        if now < checked:
            raise RunPodError("RunPod occupancy evidence is newer than submission time")
        if now >= valid_until:
            raise RunPodError("RunPod occupancy evidence expired before submission")

    def validate_before_create(self, plan: ApprovedExecutionPlan, *, now_utc: datetime) -> None:
        self._validate_common(plan, now_utc=now_utc)
        if self.active_pod_ids:
            raise RunPodError("RunPod account is busy; another non-terminated Pod exists")

    def validate_after_create(
        self,
        plan: ApprovedExecutionPlan,
        *,
        expected_pod_id: str,
        now_utc: datetime,
    ) -> None:
        self._validate_common(plan, now_utc=now_utc)
        if not isinstance(expected_pod_id, str) or not expected_pod_id.strip():
            raise RunPodError("expected created Pod id is required")
        if self.active_pod_ids != (expected_pod_id.strip(),):
            raise RunPodError(
                "RunPod account exclusivity was lost after create; expected only the newly created Pod"
            )


def build_account_occupancy_evidence(
    plan: ApprovedExecutionPlan,
    pods: Iterable[Mapping[str, Any]],
    *,
    checked_at_utc: datetime,
    ttl_seconds: int = 30,
) -> RunPodAccountOccupancyEvidence:
    """Normalize an account-level List Pods response into short-lived evidence."""

    plan.validate_shape()
    checked = require_utc(checked_at_utc, "checked_at_utc")
    ttl_seconds = validate_inventory_evidence_ttl_seconds(
        ttl_seconds, evidence_kind="occupancy"
    )

    active: list[str] = []
    normalized: list[dict[str, str]] = []
    for pod in pods:
        if not isinstance(pod, Mapping):
            raise RunPodError("RunPod occupancy Pod entry must be an object")
        pod_id = pod.get("id")
        status = pod.get("status")
        if not isinstance(pod_id, str) or not pod_id.strip():
            raise RunPodError("RunPod occupancy Pod id is required")
        if not isinstance(status, str) or not status.strip():
            raise RunPodError("RunPod occupancy Pod status is required")
        pod_id = pod_id.strip()
        status = status.strip().upper()
        normalized.append({"id": pod_id, "status": status})
        if status != _TERMINATED:
            active.append(pod_id)

    normalized.sort(key=lambda item: (item["id"], item["status"]))
    digest = sha256_digest(normalized)
    until = datetime.fromtimestamp(checked.timestamp() + ttl_seconds, tz=timezone.utc)
    return RunPodAccountOccupancyEvidence(
        plan_fingerprint=plan.fingerprint(),
        active_pod_ids=tuple(sorted(active)),
        checked_at_utc=format_utc(checked, "checked_at_utc"),
        valid_until_utc=format_utc(until, "checked_at_utc"),
        verification_reference=f"runpod-account-pods:sha256:{digest}",
    )
