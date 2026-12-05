"""Provider-only contracts with no Gateway, database, OAuth, or host imports."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .provider_lifecycle_contract import (
    PROVIDER_OBSERVATION_STATES,
    PROVIDER_TERMINAL_STATES,
    PUBLIC_CLEANUP_STATES,
)


@dataclass(frozen=True)
class Observation:
    state: str
    result: dict | None = None

    @property
    def is_terminal(self) -> bool:
        return self.state in PROVIDER_TERMINAL_STATES

    def __post_init__(self) -> None:
        if self.state not in PROVIDER_OBSERVATION_STATES:
            raise ValueError("Provider returned an unsupported state")
        if self.result is not None:
            if not isinstance(self.result, dict):
                raise ValueError("Provider returned an invalid observation result")
            if ("cleanup_state" in self.result and
                    self.result["cleanup_state"] not in PUBLIC_CLEANUP_STATES):
                raise ValueError("Provider returned an unsupported cleanup state")


def is_successful_candidate_observation(
    observation: Observation, provider: str, source_sha: str,
) -> bool:
    """Check the result claims common to successful provider candidates."""
    if not isinstance(observation, Observation) or observation.state != "succeeded":
        return False
    result = observation.result
    exit_code = result.get("exit_code") if isinstance(result, Mapping) else None
    return (
        isinstance(result, Mapping) and result.get("provider") == provider and
        result.get("source_sha") == source_sha and result.get("gpu_used") is True and
        type(exit_code) is int and exit_code == 0
    )


def provider_run_identity(run: Mapping[str, Any], provider_name: str) -> dict[str, object]:
    """Validate the run identity claims common to provider execution handles."""

    plan = run.get("plan")
    if not isinstance(plan, Mapping):
        raise ValueError(f"{provider_name} run plan is unavailable")
    identity: dict[str, object] = {
        "run_id": run.get("id"),
        "plan_fingerprint": run.get("fingerprint"),
        "image_digest": plan.get("image_digest"),
        "started_at": run.get("started_at"),
    }
    if (not isinstance(identity["run_id"], str) or
            not isinstance(identity["plan_fingerprint"], str) or
            not isinstance(identity["image_digest"], str) or
            type(identity["started_at"]) is not int):
        raise ValueError(f"{provider_name} run identity is incomplete")
    return identity


def bounded_text(chunks, maximum: int) -> tuple[str, bool]:
    if type(maximum) is not int or maximum < 0:
        raise ValueError("maximum must be a nonnegative integer")
    output = bytearray()
    for chunk in chunks:
        raw = chunk.encode("utf-8") if isinstance(chunk, str) else bytes(chunk)
        remaining = maximum - len(output)
        output.extend(raw[:remaining])
        if len(raw) > remaining:
            return output.decode("utf-8", errors="replace"), True
    return output.decode("utf-8", errors="replace"), False
