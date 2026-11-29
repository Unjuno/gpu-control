"""Bounded JSON object decoding for persisted control-plane contracts."""

from __future__ import annotations

import json
from typing import Any


class JsonObjectError(ValueError):
    """Raised when JSON cannot be decoded as an unambiguous object."""


def load_json_object(
    value: object,
    label: str,
    *,
    max_bytes: int | None = None,
    too_large_message: str | None = None,
    invalid_json_message: str | None = None,
    invalid_utf8_message: str | None = None,
) -> dict[str, Any]:
    """Decode one JSON object, rejecting duplicate keys and optional byte excess.

    Callers retain their domain error type, input-size policy, and established
    error messages by translating ``JsonObjectError`` at their boundary.
    """

    if not isinstance(value, str) or not value.strip():
        raise JsonObjectError(f"{label} JSON is required")

    if max_bytes is not None:
        if len(value) > max_bytes:
            raise JsonObjectError(
                too_large_message
                or f"{label} JSON exceeds maximum size {max_bytes} bytes"
            )
        try:
            encoded = value.encode("utf-8")
        except UnicodeEncodeError as exc:
            if invalid_utf8_message is None:
                raise
            raise JsonObjectError(invalid_utf8_message) from exc
        if len(encoded) > max_bytes:
            raise JsonObjectError(
                too_large_message
                or f"{label} JSON exceeds maximum size {max_bytes} bytes"
            )

    def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, item in pairs:
            if key in result:
                raise JsonObjectError(f"{label} contains duplicate field: {key}")
            result[key] = item
        return result

    try:
        payload = json.loads(value, object_pairs_hook=reject_duplicate_keys)
    except JsonObjectError:
        raise
    except (TypeError, ValueError, RecursionError) as exc:
        raise JsonObjectError(
            invalid_json_message or f"{label} must be valid JSON"
        ) from exc

    if not isinstance(payload, dict):
        raise JsonObjectError(f"{label} must be a JSON object")
    return payload
