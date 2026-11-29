"""Bounded JSON object decoding for control-plane and provider contracts."""

from __future__ import annotations

import json
from typing import Any


class JsonObjectError(ValueError):
    """Raised when JSON cannot be decoded as an unambiguous object."""

    def __init__(self, message: str, *, reason: str, field: str | None = None) -> None:
        self.reason = reason
        self.field = field
        super().__init__(message)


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

    if isinstance(value, bytes):
        if max_bytes is not None and len(value) > max_bytes:
            raise JsonObjectError(
                too_large_message
                or f"{label} JSON exceeds maximum size {max_bytes} bytes",
                reason="too_large",
            )
        try:
            text = value.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise JsonObjectError(
                invalid_utf8_message or f"{label} JSON must be valid UTF-8 text",
                reason="invalid_utf8",
            ) from exc
    elif isinstance(value, str):
        if not value.strip():
            raise JsonObjectError(f"{label} JSON is required", reason="required")
        text = value
    else:
        raise JsonObjectError(f"{label} JSON is required", reason="required")

    if max_bytes is not None and isinstance(value, str):
        if len(text) > max_bytes:
            raise JsonObjectError(
                too_large_message
                or f"{label} JSON exceeds maximum size {max_bytes} bytes",
                reason="too_large",
            )
        try:
            encoded = text.encode("utf-8")
        except UnicodeEncodeError as exc:
            if invalid_utf8_message is None:
                raise
            raise JsonObjectError(invalid_utf8_message, reason="invalid_utf8") from exc
        if len(encoded) > max_bytes:
            raise JsonObjectError(
                too_large_message
                or f"{label} JSON exceeds maximum size {max_bytes} bytes",
                reason="too_large",
            )

    def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, item in pairs:
            if key in result:
                raise JsonObjectError(
                    f"{label} contains duplicate field: {key}",
                    reason="duplicate_field",
                    field=key,
                )
            result[key] = item
        return result

    try:
        payload = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except JsonObjectError:
        raise
    except (TypeError, ValueError, RecursionError) as exc:
        raise JsonObjectError(
            invalid_json_message or f"{label} must be valid JSON",
            reason="invalid_json",
        ) from exc

    if not isinstance(payload, dict):
        raise JsonObjectError(f"{label} must be a JSON object", reason="not_object")
    return payload
