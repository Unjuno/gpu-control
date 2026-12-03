"""Validation and canonical identity for untrusted provider create challenges."""
from __future__ import annotations

import hashlib
import json
import re

from gpu_control.canonical_json import canonical_json


_SECRET_KEY = re.compile(
    r"(secret|credential|password|api.?key|access.?token|bearer|token|"
    r"completion.?key|signing.?key|private.?key)", re.IGNORECASE,
)


def canonical_provider_account_challenge(request_challenge: dict):
    """Return normalized safe JSON and its digest, or ``None`` when unsafe.

    Challenges come from provider adapters and are persisted for exact-run
    recovery. Bound encoded size and recursive traversal independently, and
    reject secret-like field names before storing the normalized value.
    """
    if not isinstance(request_challenge, dict) or not request_challenge:
        return None
    try:
        encoded = canonical_json(request_challenge)
        encoded_bytes = encoded.encode("utf-8")
        if len(encoded_bytes) > 16_384:
            return None

        def contains_secret_key(value, depth=0):
            if depth > 64:
                return True
            if isinstance(value, dict):
                return any(
                    _SECRET_KEY.search(str(key)) or contains_secret_key(item, depth + 1)
                    for key, item in value.items()
                )
            # JSON encoding treats tuples as arrays, so scan both container types.
            if isinstance(value, (list, tuple)):
                return any(contains_secret_key(item, depth + 1) for item in value)
            return False

        if contains_secret_key(request_challenge):
            return None
        normalized = json.loads(encoded)
    except (TypeError, ValueError, RecursionError):
        return None
    return normalized, hashlib.sha256(encoded_bytes).hexdigest()
