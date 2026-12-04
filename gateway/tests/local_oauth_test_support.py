"""Shared PKCE challenge builder for local OAuth contracts."""

import base64
import hashlib


def challenge(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
