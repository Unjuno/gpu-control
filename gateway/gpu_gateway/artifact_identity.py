"""Lexical identity contract for private Gateway artifacts."""
from __future__ import annotations

import hashlib
import re

from gpu_control.hex import LOWERCASE_HEX_64_FRAGMENT, LOWERCASE_HEX_64_PATTERN

ARTIFACT_ID_PATTERN = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}"
ARTIFACT_ID_FIELD_PATTERN = rf"^(?:{ARTIFACT_ID_PATTERN})$"
ARTIFACT_SHA256_FIELD_PATTERN = LOWERCASE_HEX_64_PATTERN
_ARTIFACT_ID = re.compile(ARTIFACT_ID_PATTERN)
ARTIFACT_SCOPE_NAME_PATTERN = LOWERCASE_HEX_64_PATTERN
ARTIFACT_BLOB_NAME_PATTERN = rf"^{LOWERCASE_HEX_64_FRAGMENT}\.blob$"
_ARTIFACT_SHA256 = re.compile(LOWERCASE_HEX_64_PATTERN)
_ARTIFACT_SCOPE_NAME = re.compile(ARTIFACT_SCOPE_NAME_PATTERN)
_ARTIFACT_BLOB_NAME = re.compile(ARTIFACT_BLOB_NAME_PATTERN)


def artifact_scope_name(owner: str, run_id: str) -> str:
    """Return the stable filesystem scope name for an owner and run pair."""
    return hashlib.sha256((owner + "\0" + run_id).encode()).hexdigest()


def artifact_blob_name(artifact_id: str) -> str:
    """Return the stable content-addressed filename for an artifact ID."""
    return hashlib.sha256(artifact_id.encode()).hexdigest() + ".blob"


def is_artifact_id(value: object) -> bool:
    """Return whether value is an exact artifact identifier."""
    return isinstance(value, str) and _ARTIFACT_ID.fullmatch(value) is not None


def is_artifact_sha256(value: object) -> bool:
    """Return whether value is an exact lowercase SHA-256 artifact digest."""
    return isinstance(value, str) and _ARTIFACT_SHA256.fullmatch(value) is not None


def is_artifact_scope_name(value: object) -> bool:
    """Return whether value is a canonical hashed artifact scope directory."""
    return isinstance(value, str) and _ARTIFACT_SCOPE_NAME.fullmatch(value) is not None


def is_artifact_blob_name(value: object) -> bool:
    """Return whether value is a canonical content-addressed artifact blob name."""
    return isinstance(value, str) and _ARTIFACT_BLOB_NAME.fullmatch(value) is not None
