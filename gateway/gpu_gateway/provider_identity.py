"""Lexical identity contract shared by Gateway provider boundaries."""
from __future__ import annotations

import re


GATEWAY_PROVIDER_ID_PATTERN = r"[a-z][a-z0-9_-]{0,31}"
GATEWAY_PROVIDER_ID_FIELD_PATTERN = rf"^(?:{GATEWAY_PROVIDER_ID_PATTERN})$"
_GATEWAY_PROVIDER_ID = re.compile(GATEWAY_PROVIDER_ID_PATTERN)


def is_gateway_provider_id(value: object) -> bool:
    """Return whether value is an exact Gateway provider identifier."""
    return isinstance(value, str) and _GATEWAY_PROVIDER_ID.fullmatch(value) is not None
