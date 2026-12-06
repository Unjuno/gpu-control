"""Lexical syntax shared by Gateway Ed25519 signing-key identifiers."""
from __future__ import annotations

import re


SIGNING_KEY_ID_LABEL_PATTERN = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"
SIGNING_KEY_ID_LABEL_FIELD_PATTERN = rf"^(?:{SIGNING_KEY_ID_LABEL_PATTERN})$"
_SIGNING_KEY_ID_LABEL = re.compile(SIGNING_KEY_ID_LABEL_PATTERN)


def is_signing_key_id_label(value: object) -> bool:
    """Return whether value is one exact bounded signing-key label."""
    return isinstance(value, str) and _SIGNING_KEY_ID_LABEL.fullmatch(value) is not None
