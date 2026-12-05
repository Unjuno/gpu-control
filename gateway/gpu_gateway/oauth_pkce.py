"""Shared PKCE S256 challenge encoding for Gateway OAuth flows."""

from __future__ import annotations

import base64
import hashlib


def s256_code_challenge(verifier: str) -> str:
    """Encode the RFC 7636 S256 challenge without base64 padding."""
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
