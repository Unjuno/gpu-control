"""System clock used by RunPod provider boundaries."""

from __future__ import annotations

from datetime import datetime, timezone


def utc_now() -> datetime:
    """Return the current aware UTC time for RunPod provider boundaries."""

    return datetime.now(timezone.utc)
