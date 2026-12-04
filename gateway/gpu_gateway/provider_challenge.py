"""Validate and bind provider-supplied allocation challenges before persistence."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re


_SECRET_KEY = re.compile(
    r"(secret|credential|password|api.?key|access.?token|bearer|token|"
    r"completion.?key|signing.?key|private.?key)",
    re.IGNORECASE,
)
_MAX_CHALLENGE_BYTES = 16_384
_MAX_CHALLENGE_DEPTH = 64


@dataclass(frozen=True)
class ProviderChallengeBinding:
    """Canonical JSON payload and digest that identify one safe create request."""

    payload: dict
    sha256: str


def bind_provider_challenge(request_challenge: object) -> ProviderChallengeBinding | None:
    """Return a bounded, secret-key-free canonical challenge binding.

    Provider adapter output is untrusted. Reject unsupported JSON values,
    oversized payloads, deeply nested objects and keys that could persist
    credentials. Tuples are scanned as arrays because ``json.dumps`` accepts
    them and serializes them as arrays.
    """
    if not isinstance(request_challenge, dict) or not request_challenge:
        return None
    try:
        encoded = json.dumps(
            request_challenge,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        encoded_bytes = encoded.encode("utf-8")
        if len(encoded_bytes) > _MAX_CHALLENGE_BYTES:
            return None

        def contains_secret_key(value: object, depth: int = 0) -> bool:
            if depth > _MAX_CHALLENGE_DEPTH:
                return True
            if isinstance(value, dict):
                return any(
                    _SECRET_KEY.search(str(key)) is not None
                    or contains_secret_key(item, depth + 1)
                    for key, item in value.items()
                )
            if isinstance(value, (list, tuple)):
                return any(contains_secret_key(item, depth + 1) for item in value)
            return False

        if contains_secret_key(request_challenge):
            return None
        payload = json.loads(encoded)
    except (TypeError, ValueError, RecursionError):
        return None

    return ProviderChallengeBinding(
        payload=payload,
        sha256=hashlib.sha256(encoded_bytes).hexdigest(),
    )
