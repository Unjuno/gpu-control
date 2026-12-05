"""Stable provider adapter data and protocol contracts.

This module has no dependency on adapter implementations or orchestration.
Implementations and the worker may depend on these types without importing
one another.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .provider_lifecycle_contract import (
    PROVIDER_OBSERVATION_STATES, PROVIDER_TERMINAL_STATES,
    PUBLIC_CLEANUP_STATES,
)


class InvalidProviderObservation(ValueError):
    """Malformed observation with any independently validated terminal state."""

    def __init__(self, message: str, *, terminal_state: str | None = None) -> None:
        super().__init__(message)
        self.terminal_state = terminal_state


@dataclass(frozen=True)
class Observation:
    state: str
    result: dict | None = None
    artifacts: tuple["ArtifactPayload", ...] = ()
    candidate_receipt: dict | None = None

    def __post_init__(self):
        if self.state not in PROVIDER_OBSERVATION_STATES:
            raise ValueError("Backend returned an unsupported state")
        if self.result is not None and not isinstance(self.result, dict):
            raise ValueError("Backend returned an invalid result payload")
        if (self.result is not None and "cleanup_state" in self.result and
                self.result["cleanup_state"] not in PUBLIC_CLEANUP_STATES):
            raise ValueError("Backend returned an invalid provider cleanup claim")
        if not isinstance(self.artifacts, tuple):
            raise ValueError("Backend returned invalid artifact payloads")
        if any(not isinstance(artifact, ArtifactPayload) for artifact in self.artifacts):
            raise ValueError("Backend returned invalid artifact payloads")
        if self.candidate_receipt is not None and not isinstance(self.candidate_receipt, dict):
            raise ValueError("Backend returned an invalid candidate receipt")


def normalize_observation(value: object, *, expected_run_id: str) -> Observation:
    """Convert provider-runtime observations into the Gateway-owned contract.

    Provider adapters are shared with Sites and intentionally avoid importing
    Gateway types. Normalize their structural result once at the worker boundary
    so Gateway-only fields such as inline artifact payloads have safe defaults.
    """
    state = getattr(value, "state", None)
    terminal_state = (state if isinstance(state, str) and state in PROVIDER_TERMINAL_STATES
                      else None)
    if not isinstance(expected_run_id, str) or not expected_run_id:
        raise InvalidProviderObservation(
            "Gateway run identity is required to normalize an observation",
            terminal_state=terminal_state,
        )
    try:
        observation = Observation(
            state=state,
            result=getattr(value, "result", None),
            artifacts=getattr(value, "artifacts", ()),
            candidate_receipt=getattr(value, "candidate_receipt", None),
        )
    except ValueError as exc:
        raise InvalidProviderObservation(str(exc), terminal_state=terminal_state) from exc
    if (observation.result is not None and "run_id" in observation.result and
            observation.result["run_id"] != expected_run_id):
        raise InvalidProviderObservation(
            "Backend returned a result for a different run",
            terminal_state=terminal_state,
        )
    return observation


@dataclass(frozen=True)
class ArtifactPayload:
    artifact_id: str
    data: bytes
    media_type: str

    def __post_init__(self):
        if not isinstance(self.artifact_id, str):
            raise ValueError("Backend returned an invalid artifact ID")
        if not isinstance(self.data, bytes):
            raise ValueError("Backend returned invalid artifact bytes")
        if not isinstance(self.media_type, str):
            raise ValueError("Backend returned an invalid artifact media type")


@dataclass(frozen=True)
class ProviderAccountLeaseRequest:
    """Non-secret adapter input committed before a RunPod create request."""

    core_plan_fingerprint: str
    authorization_id: str
    request_challenge: dict


class Backend(Protocol):
    """Terminal inspect() must mean billable compute is released.

    start consumes the persisted, approved plan. Reconcile must never create.
    Provider-specific permit and cleanup gates remain the adapter's responsibility.
    """

    def start(self, run: dict) -> dict: ...
    def inspect(self, handle: dict) -> Observation: ...
    def cancel(self, handle: dict) -> None: ...
    def reconcile(self, run: dict) -> dict | None: ...


class CandidateBoundBackend(Protocol):
    """Execution contract for a plan bound to one provider resource."""

    def start_candidate_bound(self, run: dict) -> dict: ...
    def capture(self, handle: dict) -> Observation: ...
    def validate_candidate_observation(self, run: dict,
                                       observation: Observation) -> bool: ...
    def cancel(self, handle: dict) -> None: ...
    def reconcile(self, run: dict) -> dict | None: ...
    def cleanup(self, handle: dict) -> None: ...
    def is_clean(self, handle: dict) -> bool: ...


class RunPodAccountLeaseBackend(Protocol):
    """RunPod contract for durable account-wide allocation fencing."""

    def prepare_provider_account_lease(self, run: dict) -> ProviderAccountLeaseRequest: ...
    def start_candidate_bound_with_account_lease(self, run: dict,
                                                 request_challenge: dict) -> dict: ...
    def reconcile_candidate_bound_with_account_lease(self, run: dict,
                                                      request_challenge: dict) -> dict | None: ...
    def provider_job_id(self, handle: dict) -> str: ...
