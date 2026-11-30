"""Translate the normalized RunPod Pod status field into control-plane state."""

from __future__ import annotations

from typing import Any, Mapping

from ..lifecycle import JobState
from .runpod_errors import RunPodError


def translate_runpod_status(pod: Mapping[str, Any]) -> JobState:
    """Translate only unambiguous normalized RunPod states."""

    status = pod.get("status")
    if status in {"PROVISIONING", "STARTING"}:
        return JobState.SUBMITTED
    if status == "RUNNING":
        return JobState.RUNNING
    if status == "ERROR":
        return JobState.FAILED
    if status == "TERMINATED":
        return JobState.CANCELLED
    if status == "EXITED":
        raise RunPodError(
            "RunPod EXITED is ambiguous; workload completion evidence is required before assigning a terminal outcome"
        )
    raise RunPodError("RunPod pod status is unknown or missing")
