"""Shared lexical contract for trimmed control-plane text."""

from __future__ import annotations


def require_control_text(
    value: object,
    field: str,
    *,
    error_type: type[Exception],
    max_length: int | None = None,
) -> str:
    """Validate trimmed control-plane text, optionally bounding its length."""
    if not isinstance(value, str) or not value.strip():
        raise error_type(f"{field} is required")
    if value != value.strip():
        raise error_type(f"{field} must not contain surrounding whitespace")
    if max_length is not None and len(value) > max_length:
        raise error_type(f"{field} exceeds maximum length {max_length}")
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise error_type(f"{field} must not contain control characters")
    return value


def require_nonempty_canonical_text(
    value: object,
    field: str,
    *,
    error_type: type[Exception],
) -> str:
    """Apply the legacy nonempty-text error contract over shared validation."""
    try:
        return require_control_text(value, field, error_type=error_type)
    except error_type as exc:
        raise error_type(f"{field} must be nonempty canonical text") from exc
