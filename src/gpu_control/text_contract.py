"""Shared lexical contract for trimmed, bounded control-plane text."""

from __future__ import annotations


def require_bounded_text(
    value: object,
    field: str,
    *,
    max_length: int,
    error_type: type[Exception],
) -> str:
    """Validate canonical text while preserving the caller's domain error type."""
    if not isinstance(value, str) or not value.strip():
        raise error_type(f"{field} is required")
    if value != value.strip():
        raise error_type(f"{field} must not contain surrounding whitespace")
    if len(value) > max_length:
        raise error_type(f"{field} exceeds maximum length {max_length}")
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise error_type(f"{field} must not contain control characters")
    return value
