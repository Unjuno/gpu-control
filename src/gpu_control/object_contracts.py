"""Shared structural checks for versioned control-plane object contracts."""

from __future__ import annotations

from typing import Any, Mapping


def require_mapping(
    payload: object,
    label: str,
    *,
    error_type: type[Exception],
) -> Mapping[str, Any]:
    """Require a mapping while preserving the caller's domain error contract."""
    if not isinstance(payload, Mapping):
        raise error_type(f"{label} must be a JSON object")
    return payload


def require_exact_keys(
    payload: Mapping[str, Any],
    expected: set[str],
    label: str,
    *,
    error_type: type[ValueError],
) -> None:
    """Reject missing and unknown object keys with the caller's domain error."""
    actual = set(payload)
    missing = expected - actual
    unknown = actual - expected
    if missing:
        raise error_type(f"{label} is missing fields: {', '.join(sorted(missing))}")
    if unknown:
        raise error_type(f"{label} contains unknown fields: {', '.join(sorted(unknown))}")
