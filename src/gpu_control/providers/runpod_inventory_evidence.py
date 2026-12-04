"""Shared validity bounds for short-lived account-wide Pod inventory evidence."""

from __future__ import annotations

from typing import Literal

from .runpod_errors import RunPodError


MAX_RUNPOD_INVENTORY_EVIDENCE_TTL_SECONDS = 60


def validate_inventory_evidence_ttl_seconds(
    value: object,
    *,
    evidence_kind: Literal["occupancy", "inventory"],
) -> int:
    """Validate the shared inventory TTL while preserving boundary-specific errors."""
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 1 <= value <= MAX_RUNPOD_INVENTORY_EVIDENCE_TTL_SECONDS
    ):
        raise RunPodError(
            f"RunPod {evidence_kind} ttl_seconds must be between 1 and "
            f"{MAX_RUNPOD_INVENTORY_EVIDENCE_TTL_SECONDS}"
        )
    return value
