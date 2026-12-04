"""Shared low-level codec for timezone-aware UTC timestamps."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone


class UtcTimestampError(ValueError):
    """Timestamp codec failure with a stable machine-readable reason."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def require_utc_datetime(value: object) -> datetime:
    """Validate and normalize a datetime to UTC."""

    if not isinstance(value, datetime):
        raise UtcTimestampError("not_datetime")
    offset = value.utcoffset()
    if value.tzinfo is None or offset is None:
        raise UtcTimestampError("not_aware")
    if offset != timedelta(0):
        raise UtcTimestampError("not_utc")
    return value.astimezone(timezone.utc)


def parse_iso_datetime(value: object, *, strip_whitespace: bool = False) -> datetime:
    """Parse an ISO 8601 datetime, preserving its offset or naive form.

    ``strip_whitespace`` is explicit because existing persisted contracts differ
    on whether surrounding whitespace is accepted.
    """

    if not isinstance(value, str) or not value.strip():
        raise UtcTimestampError("required")
    if strip_whitespace:
        text = value.strip()
    else:
        if value != value.strip():
            raise UtcTimestampError("surrounding_whitespace")
        text = value
    normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        return datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise UtcTimestampError("invalid_iso8601") from exc


def parse_utc_timestamp(value: object, *, strip_whitespace: bool = False) -> datetime:
    """Parse an ISO 8601 timestamp and require its offset to be UTC."""

    parsed = parse_iso_datetime(value, strip_whitespace=strip_whitespace)
    return require_utc_datetime(parsed)


def format_utc_timestamp(value: object) -> str:
    """Format an aware UTC datetime using the canonical ``Z`` suffix."""

    return require_utc_datetime(value).isoformat().replace("+00:00", "Z")
