from __future__ import annotations

import hashlib


def digest_opaque_token(value: str) -> str:
    """Return the lowercase SHA-256 digest used to persist an opaque token."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()
