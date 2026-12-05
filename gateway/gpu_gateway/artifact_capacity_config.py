"""Canonical environment parser for Gateway artifact capacity settings."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


ARTIFACT_CAPACITY_ENVIRONMENT_NAMES = (
    "GATEWAY_ARTIFACT_DIR",
    "GATEWAY_ARTIFACT_MIN_FREE_BYTES",
)


@dataclass(frozen=True)
class ArtifactCapacitySettings:
    artifact_dir: str
    minimum_free_bytes: int

    @classmethod
    def from_environment(cls, environment: Mapping[str, str]) -> "ArtifactCapacitySettings":
        """Parse the shared settings without reading process-global state."""
        try:
            minimum_free_bytes = int(environment.get("GATEWAY_ARTIFACT_MIN_FREE_BYTES", "0"))
        except (TypeError, ValueError):
            raise ValueError("GATEWAY_ARTIFACT_MIN_FREE_BYTES must be an integer") from None
        return cls(
            artifact_dir=environment.get("GATEWAY_ARTIFACT_DIR", ""),
            minimum_free_bytes=minimum_free_bytes,
        )
