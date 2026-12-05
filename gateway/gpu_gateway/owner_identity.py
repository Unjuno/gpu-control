"""Stable owner identity derivation shared by authentication and migration."""

from __future__ import annotations

import hashlib


def owner_identity_digest(issuer: str, subject: str) -> str:
    """Derive the persisted owner key from its exact issuer and subject."""
    return hashlib.sha256((issuer + "\x00" + subject).encode()).hexdigest()
