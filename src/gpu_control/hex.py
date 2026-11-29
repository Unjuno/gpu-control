"""Canonical lowercase hexadecimal syntax used by the Python control plane."""
from __future__ import annotations

import re


def lowercase_hex_fragment(digit_count: int) -> str:
    """Return an unanchored lowercase-hex regex fragment of a fixed width."""
    if isinstance(digit_count, bool) or not isinstance(digit_count, int) or digit_count < 1:
        raise ValueError("hex digit count must be a positive integer")
    return rf"[0-9a-f]{{{digit_count}}}"


def lowercase_hex_pattern(digit_count: int, *, prefix: str = "") -> str:
    """Return a whole-value regex pattern for lowercase hex, optionally prefixed."""
    if not isinstance(prefix, str):
        raise TypeError("hex pattern prefix must be text")
    return rf"^{re.escape(prefix)}{lowercase_hex_fragment(digit_count)}$"


def lowercase_hex_range_fragment(min_digits: int, max_digits: int) -> str:
    """Return an unanchored lowercase-hex regex fragment with an inclusive range."""
    for value in (min_digits, max_digits):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError("hex digit bounds must be positive integers")
    if min_digits > max_digits:
        raise ValueError("minimum hex digit count exceeds maximum")
    return rf"[0-9a-f]{{{min_digits},{max_digits}}}"


def lowercase_hex_range_pattern(min_digits: int, max_digits: int) -> str:
    """Return a whole-value regex pattern with an inclusive lowercase-hex range."""
    return rf"^{lowercase_hex_range_fragment(min_digits, max_digits)}$"


LOWERCASE_HEX_12_FRAGMENT = lowercase_hex_fragment(12)
LOWERCASE_HEX_32_FRAGMENT = lowercase_hex_fragment(32)
LOWERCASE_HEX_40_FRAGMENT = lowercase_hex_fragment(40)
LOWERCASE_HEX_64_FRAGMENT = lowercase_hex_fragment(64)
LOWERCASE_HEX_12_PATTERN = lowercase_hex_pattern(12)
LOWERCASE_HEX_32_PATTERN = lowercase_hex_pattern(32)
LOWERCASE_HEX_40_PATTERN = lowercase_hex_pattern(40)
LOWERCASE_HEX_64_PATTERN = lowercase_hex_pattern(64)
LOWERCASE_HEX_12_64_FRAGMENT = lowercase_hex_range_fragment(12, 64)
LOWERCASE_HEX_32_64_FRAGMENT = lowercase_hex_range_fragment(32, 64)
LOWERCASE_HEX_12_64_PATTERN = lowercase_hex_range_pattern(12, 64)
LOWERCASE_HEX_32_64_PATTERN = lowercase_hex_range_pattern(32, 64)
LOWERCASE_SHA256_FRAGMENT = f"sha256:{LOWERCASE_HEX_64_FRAGMENT}"
LOWERCASE_SHA256_PATTERN = lowercase_hex_pattern(64, prefix="sha256:")
