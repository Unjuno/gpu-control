"""Canonical JSON encoding and fingerprints for persisted control-plane data."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from enum import Enum
from typing import Any


def json_compatible_value(value: Any) -> Any:
    """Convert domain scalar and collection values to the shared JSON shape."""
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    if isinstance(value, tuple):
        return [json_compatible_value(item) for item in value]
    if isinstance(value, dict):
        return {key: json_compatible_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_compatible_value(item) for item in value]
    return value


def canonical_json(value: Any) -> str:
    """Return the stable JSON representation used for Python fingerprints."""
    return json.dumps(
        value,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def canonical_json_bytes(value: Any) -> bytes:
    """Return the ASCII bytes for the stable canonical JSON representation."""
    return canonical_json(value).encode("ascii")


def sha256_digest(value: Any) -> str:
    """Return lowercase SHA-256 hex for canonical JSON data."""
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def sha256_fingerprint(value: Any) -> str:
    """Return a namespaced SHA-256 fingerprint of canonical JSON data."""
    return f"sha256:{sha256_digest(value)}"
