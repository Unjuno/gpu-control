"""Bounded JSON object decoding for control-plane and provider contracts."""

from __future__ import annotations

import json
import math
from typing import Any


class JsonObjectError(ValueError):
    """Raised when JSON cannot be decoded as an unambiguous object."""

    def __init__(self, message: str, *, reason: str, field: str | None = None) -> None:
        self.reason = reason
        self.field = field
        super().__init__(message)


class _NonStandardJsonConstant:
    """Temporary marker retaining a JSON constant's location until rejection."""

    __slots__ = ()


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

    payload = load_json_value(
        value,
        label,
        max_bytes=max_bytes,
        too_large_message=too_large_message,
        invalid_json_message=invalid_json_message,
        invalid_utf8_message=invalid_utf8_message,
    )
    if not isinstance(payload, dict):
        raise JsonObjectError(f"{label} must be a JSON object", reason="not_object")
    return payload


def load_json_value(
    value: object,
    label: str,
    *,
    max_bytes: int | None = None,
    too_large_message: str | None = None,
    invalid_json_message: str | None = None,
    invalid_utf8_message: str | None = None,
) -> Any:
    """Decode one bounded, finite JSON value, rejecting duplicate object keys.

    This is the syntax/encoding owner for JSON byte contracts whose top-level
    shape is defined by their domain. Use ``load_json_object`` when that shape
    is specifically an object.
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

    def mark_nonstandard_constant(_value: str) -> _NonStandardJsonConstant:
        return _NonStandardJsonConstant()

    try:
        payload = json.loads(
            text,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=mark_nonstandard_constant,
        )
    except JsonObjectError:
        raise
    except (TypeError, ValueError, RecursionError) as exc:
        raise JsonObjectError(
            invalid_json_message or f"{label} must be valid JSON",
            reason="invalid_json",
        ) from exc

    invalid_number_path = None
    invalid_number_reason = None
    pending = [(payload, "")]
    while pending:
        item, path = pending.pop()
        if isinstance(item, _NonStandardJsonConstant):
            invalid_number_path = path or "$"
            invalid_number_reason = "non_standard_constant"
            break
        if isinstance(item, float) and not math.isfinite(item):
            invalid_number_path = path or "$"
            invalid_number_reason = "non_finite_number"
            break
        if isinstance(item, dict):
            pending.extend(
                (child, f"{path}.{key}" if path else str(key))
                for key, child in reversed(tuple(item.items()))
            )
        elif isinstance(item, list):
            pending.extend(
                (child, f"{path}[{index}]")
                for index, child in reversed(tuple(enumerate(item)))
            )
    if invalid_number_path is not None:
        raise JsonObjectError(
            f"{label} contains a non-finite number at {invalid_number_path}",
            reason=invalid_number_reason or "non_finite_number",
            field=invalid_number_path,
        )

    return payload
