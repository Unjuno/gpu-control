"""Shared bounded signing boundary for Gateway authorization envelopes.

Domain-specific authorization modules own their claims and policy checks. This
module owns the common scalar-envelope encoding and Ed25519 signature contract.
"""
from __future__ import annotations

import base64
import re

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from gpu_control.canonical_json import canonical_json


MAX_SIGNED_AUTHORIZATION_BYTES = 16_384
_SIGNATURE = re.compile(r"^[A-Za-z0-9_-]{86}$")


class SignedAuthorizationError(ValueError):
    """A shared signed-envelope encoding or signature check failed."""


def canonical_authorization_bytes(value: object) -> bytes:
    """Return canonical bytes for a bounded flat JSON authorization object."""
    if type(value) is not dict:
        raise SignedAuthorizationError("authorization must be a JSON object")
    for key, item in value.items():
        if type(key) is not str or len(key) > 64:
            raise SignedAuthorizationError("authorization field name is invalid")
        if type(item) is str:
            if len(item) > 256:
                raise SignedAuthorizationError("authorization text field exceeds the limit")
        elif type(item) is int:
            if item.bit_length() > 64:
                raise SignedAuthorizationError("authorization integer exceeds the limit")
        elif item is not None and type(item) is not bool:
            raise SignedAuthorizationError("authorization fields must be scalar JSON values")
    try:
        encoded = canonical_json(value).encode("ascii")
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
        raise SignedAuthorizationError(
            "authorization is not canonical finite JSON") from exc
    if len(encoded) > MAX_SIGNED_AUTHORIZATION_BYTES:
        raise SignedAuthorizationError("authorization exceeds the size limit")
    return encoded


def verify_ed25519_authorization_signature(
    public_key_pem: bytes,
    signature_value: object,
    message: bytes,
) -> None:
    """Verify canonical message bytes with one bounded trusted Ed25519 PEM key."""
    if (not isinstance(public_key_pem, bytes) or not public_key_pem or
            len(public_key_pem) > 8_192):
        raise SignedAuthorizationError("authorization public key is invalid")
    if not isinstance(message, bytes) or len(message) > MAX_SIGNED_AUTHORIZATION_BYTES:
        raise SignedAuthorizationError("authorization message is invalid")
    try:
        public_key = serialization.load_pem_public_key(public_key_pem)
    except (ValueError, TypeError) as exc:
        raise SignedAuthorizationError("authorization public key is invalid") from exc
    if not isinstance(public_key, Ed25519PublicKey):
        raise SignedAuthorizationError("authorization public key must be Ed25519")

    if not isinstance(signature_value, str) or not _SIGNATURE.fullmatch(signature_value):
        raise SignedAuthorizationError("authorization signature encoding is invalid")
    try:
        signature = base64.urlsafe_b64decode(signature_value + "==")
    except (ValueError, TypeError) as exc:
        raise SignedAuthorizationError("authorization signature encoding is invalid") from exc
    if (len(signature) != 64 or
            base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii") != signature_value):
        raise SignedAuthorizationError("authorization signature encoding is invalid")
    try:
        public_key.verify(signature, message)
    except InvalidSignature as exc:
        raise SignedAuthorizationError(
            "authorization signature verification failed") from exc
