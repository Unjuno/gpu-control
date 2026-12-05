"""Canonical unpadded URL-safe Base64 encoding for Ed25519 signatures."""
from __future__ import annotations

import base64
import binascii
import re


_ED25519_SIGNATURE_BYTES = 64
_ED25519_SIGNATURE_TEXT = re.compile(r"[A-Za-z0-9_-]{86}")


class SignatureEncodingError(ValueError):
    """A signature does not use the canonical Ed25519 wire encoding."""

    def __init__(self, reason: str) -> None:
        if reason not in {"encoding", "length"}:
            raise ValueError("unknown signature encoding error")
        self.reason = reason
        super().__init__(reason)


def encode_ed25519_signature(value: bytes) -> str:
    """Encode one 64-byte signature as canonical unpadded URL-safe Base64."""
    if type(value) is not bytes or len(value) != _ED25519_SIGNATURE_BYTES:
        raise SignatureEncodingError("length")
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def decode_ed25519_signature(value: object) -> bytes:
    """Decode only canonical unpadded URL-safe Base64 for a 64-byte signature."""
    if not isinstance(value, str) or not _ED25519_SIGNATURE_TEXT.fullmatch(value):
        raise SignatureEncodingError("encoding")
    try:
        decoded = base64.b64decode(value + "==", altchars=b"-_", validate=True)
    except (ValueError, binascii.Error) as exc:
        raise SignatureEncodingError("encoding") from exc
    if len(decoded) != _ED25519_SIGNATURE_BYTES:
        raise SignatureEncodingError("length")
    if encode_ed25519_signature(decoded) != value:
        raise SignatureEncodingError("encoding")
    return decoded
