"""Strict parsing for Gateway cryptographic key configuration."""
from __future__ import annotations

import base64
import re

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from gpu_control.json_object import JsonObjectError, load_json_value


MAX_PUBLIC_KEY_MAP_JSON_BYTES = 256 * 1024


def load_base64_hmac_key(encoded: str, *, purpose: str) -> bytes:
    """Decode a bounded base64 HMAC key without exposing its value."""
    try:
        key = base64.b64decode(encoded, validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise ValueError(f"{purpose} must be valid base64") from exc
    if not 32 <= len(key) <= 4096:
        raise ValueError(f"{purpose} must decode to 32-4096 bytes")
    return key


def load_ed25519_private_key(pem: bytes, *, purpose: str) -> Ed25519PrivateKey:
    """Load a purpose-labelled Ed25519 private key without exposing its value."""
    try:
        key = serialization.load_pem_private_key(pem, password=None)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{purpose} is invalid PEM") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError(f"{purpose} must be Ed25519")
    return key


def load_ed25519_public_key_map(
        serialized: str, *, purpose: str, key_id_pattern: str) -> dict[str, bytes]:
    """Parse a bounded purpose-specific key map and require Ed25519 PEM keys."""
    label = f"{purpose} public-key"
    try:
        raw = load_json_value(
            serialized,
            f"{label} configuration",
            max_bytes=MAX_PUBLIC_KEY_MAP_JSON_BYTES,
            invalid_json_message=f"{label} configuration is invalid JSON",
            invalid_utf8_message=f"{label} configuration is invalid JSON",
        )
    except JsonObjectError as exc:
        if exc.reason == "too_large":
            raise ValueError(f"{label} configuration exceeds its size limit") from exc
        raise ValueError(f"{label} configuration is invalid JSON") from exc
    if not isinstance(raw, dict) or len(raw) > 16:
        raise ValueError(f"{label} configuration must be an object of at most 16 keys")

    keys = {}
    for key_id, pem in raw.items():
        if (not isinstance(key_id, str) or re.fullmatch(key_id_pattern, key_id) is None or
                not isinstance(pem, str) or not pem or len(pem) > 8192):
            raise ValueError(f"{label} entry is invalid")
        try:
            encoded_pem = pem.encode("ascii")
            key = serialization.load_pem_public_key(encoded_pem)
        except (ValueError, TypeError, UnicodeEncodeError) as exc:
            raise ValueError(f"{purpose} public key is invalid PEM") from exc
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError(f"{purpose} public key must be Ed25519")
        keys[key_id] = encoded_pem
    return keys
