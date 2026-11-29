"""Canonical UTC timestamp parsing for RunPod evidence contracts."""

from __future__ import annotations

from datetime import datetime, timezone

from .runpod_v2 import RunPodV2Error


def require_utc(value: object, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise RunPodV2Error(f"{field} must be timezone-aware UTC")
    if value.utcoffset() != timezone.utc.utcoffset(value):
        raise RunPodV2Error(f"{field} must be UTC")
    return value.astimezone(timezone.utc)


def format_utc(value: datetime, field: str) -> str:
    return require_utc(value, field).isoformat().replace("+00:00", "Z")


def parse_utc(
    value: object,
    field: str,
    *,
    empty_message: str,
    whitespace_message: str | None,
    invalid_message: str,
) -> datetime:
    """Parse UTC evidence while keeping each established boundary's errors.

    A caller may leave ``whitespace_message`` unset where its existing contract
    allowed ``datetime.fromisoformat`` to decide whether surrounding whitespace
    is acceptable. Other callers pass their established strict-input message.
    """

    if not isinstance(value, str) or not value.strip():
        raise RunPodV2Error(empty_message.format(field=field))
    if whitespace_message is not None and value != value.strip():
        raise RunPodV2Error(whitespace_message.format(field=field))
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise RunPodV2Error(invalid_message.format(field=field)) from exc
    return require_utc(parsed, field)
