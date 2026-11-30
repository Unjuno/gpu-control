"""Normalized client contract consumed by the shared RunPod lifecycle."""

from __future__ import annotations

from typing import Any, Mapping, Protocol, runtime_checkable

from ..execution import ApprovedExecutionPlan
from ..human_authorization import LiveExecutionPermit


@runtime_checkable
class RunPodClient(Protocol):
    """Minimal normalized Pod operations required by ``RunPodAdapter``.

    REST versions own HTTP details and payload normalization. The shared
    lifecycle sees only the common Pod mapping and allocation operations.
    """

    def create_pod(
        self,
        payload: Mapping[str, Any],
        *,
        plan: ApprovedExecutionPlan | None = None,
        live_permit: LiveExecutionPermit | None = None,
    ) -> dict[str, object]: ...

    def get_pod(self, pod_id: str) -> dict[str, object]: ...

    def terminate_pod(self, pod_id: str) -> None: ...
