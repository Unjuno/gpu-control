"""Canonical bounded text accepted in signed authorization envelopes."""
from __future__ import annotations

import re


_AUTHORIZATION_TEXT = re.compile(r"[^\x00-\x1f\x7f]{1,256}")


def is_authorization_text(value: object) -> bool:
    """Return whether value is bounded text without controls or outer space."""
    return (
        isinstance(value, str)
        and _AUTHORIZATION_TEXT.fullmatch(value) is not None
        and value == value.strip()
    )
