"""Canonical UTC timestamp parsing for RunPod evidence contracts."""

from __future__ import annotations

from datetime import datetime

from ..utc_timestamp import (
    UtcTimestampError,
    format_utc_timestamp,
    parse_utc_timestamp,
    require_utc_datetime,
)
from .runpod_v2 import RunPodV2Error


def require_utc(value: object, field: str) -> datetime:
    try:
        return require_utc_datetime(value)
    except UtcTimestampError as exc:
        if exc.reason == "not_utc":
            raise RunPodV2Error(f"{field} must be UTC") from exc
        raise RunPodV2Error(f"{field} must be timezone-aware UTC") from exc


def format_utc(value: datetime, field: str) -> str:
    try:
        return format_utc_timestamp(value)
    except UtcTimestampError as exc:
        if exc.reason == "not_utc":
            raise RunPodV2Error(f"{field} must be UTC") from exc
        raise RunPodV2Error(f"{field} must be timezone-aware UTC") from exc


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
    delegates surrounding-whitespace handling to the shared timestamp codec.
    Other callers pass their established strict-input message.
    """

    if not isinstance(value, str) or not value.strip():
        raise RunPodV2Error(empty_message.format(field=field))
    if whitespace_message is not None and value != value.strip():
        raise RunPodV2Error(whitespace_message.format(field=field))
    try:
        return parse_utc_timestamp(value)
    except UtcTimestampError as exc:
        if exc.reason == "not_aware":
            raise RunPodV2Error(f"{field} must be timezone-aware UTC") from exc
        if exc.reason == "not_utc":
            raise RunPodV2Error(f"{field} must be UTC") from exc
        raise RunPodV2Error(invalid_message.format(field=field)) from exc
