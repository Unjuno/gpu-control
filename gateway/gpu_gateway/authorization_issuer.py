"""Lexical contract for independently issued authorization authorities."""
from __future__ import annotations

import re


AUTHORIZATION_ISSUER_PATTERN = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"
AUTHORIZATION_ISSUER_FIELD_PATTERN = rf"^(?:{AUTHORIZATION_ISSUER_PATTERN})$"
_AUTHORIZATION_ISSUER = re.compile(AUTHORIZATION_ISSUER_PATTERN)


def is_authorization_issuer(value: object) -> bool:
    """Return whether value is an exact bounded authorization issuer ID."""
    return isinstance(value, str) and _AUTHORIZATION_ISSUER.fullmatch(value) is not None
