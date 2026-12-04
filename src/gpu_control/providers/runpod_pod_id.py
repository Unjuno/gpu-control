from __future__ import annotations

from typing import Callable
from urllib.parse import quote


def encode_runpod_pod_id(
    value: object,
    *,
    invalid_value: Callable[[str], Exception],
) -> str:
    """Validate and URL-encode one Pod ID for either RunPod REST client."""

    if not isinstance(value, str) or not value.strip():
        raise invalid_value("RunPod pod id is required")
    if value != value.strip() or any(character.isspace() for character in value):
        raise invalid_value("RunPod pod id must not contain whitespace")
    return quote(value, safe="")
