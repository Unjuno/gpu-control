"""Canonical lexical contract for Gateway authorization identifiers."""
from __future__ import annotations

import re


_AUTHORIZATION_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")


def is_authorization_id(value: object) -> bool:
    """Return whether value is a bounded authorization identifier."""
    return isinstance(value, str) and _AUTHORIZATION_ID.fullmatch(value) is not None
