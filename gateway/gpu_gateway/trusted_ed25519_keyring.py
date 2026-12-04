"""Parse bounded Ed25519 public-key configuration for trusted key rings."""

from __future__ import annotations

import json
import re

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


_MAX_KEYS = 16
_MAX_PEM_LENGTH = 8192


def load_trusted_ed25519_keyring(
    configuration_json: str,
    *,
    domain: str,
    key_id_pattern: str,
) -> dict[str, bytes]:
    """Validate one domain's key IDs and load bounded Ed25519 public keys.

    The caller owns its key-ID grammar. This module owns the shared JSON,
    PEM-size, ASCII, and Ed25519 checks while retaining domain-specific errors.
    """
    try:
        raw = json.loads(configuration_json)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError(f"{domain} public-key configuration is invalid JSON") from exc
    if not isinstance(raw, dict) or len(raw) > _MAX_KEYS:
        raise ValueError(
            f"{domain} public-key configuration must be an object of at most {_MAX_KEYS} keys")

    keys: dict[str, bytes] = {}
    for key_id, pem in raw.items():
        if (not isinstance(key_id, str) or re.fullmatch(key_id_pattern, key_id) is None or
                not isinstance(pem, str) or not pem or len(pem) > _MAX_PEM_LENGTH):
            raise ValueError(f"{domain} public-key entry is invalid")
        try:
            public_key_pem = pem.encode("ascii")
            key = serialization.load_pem_public_key(public_key_pem)
        except (ValueError, TypeError, UnicodeEncodeError) as exc:
            raise ValueError(f"{domain} public key is invalid PEM") from exc
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError(f"{domain} public key must be Ed25519")
        keys[key_id] = public_key_pem
    return keys
