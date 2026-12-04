"""Lexical identity contract for private Gateway artifacts."""
from __future__ import annotations

import re


ARTIFACT_ID_PATTERN = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}"
ARTIFACT_ID_FIELD_PATTERN = rf"^(?:{ARTIFACT_ID_PATTERN})$"
_ARTIFACT_ID = re.compile(ARTIFACT_ID_PATTERN)


def is_artifact_id(value: object) -> bool:
    """Return whether value is an exact artifact identifier."""
    return isinstance(value, str) and _ARTIFACT_ID.fullmatch(value) is not None
