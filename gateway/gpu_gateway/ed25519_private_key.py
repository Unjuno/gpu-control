"""Load the Gateway's Ed25519 signing-key material."""

from __future__ import annotations

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def load_ed25519_private_key(
    pem: bytes,
    *,
    invalid_pem_message: str,
    invalid_type_message: str,
) -> Ed25519PrivateKey:
    """Parse a private key and preserve each caller's established errors."""
    try:
        key = serialization.load_pem_private_key(pem, password=None)
    except (TypeError, ValueError) as exc:
        raise ValueError(invalid_pem_message) from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError(invalid_type_message)
    return key
