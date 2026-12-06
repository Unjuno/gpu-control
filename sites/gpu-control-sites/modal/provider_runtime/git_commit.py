"""Syntax for immutable Git commit identifiers used by the Modal runtime."""
from __future__ import annotations

from .lowercase_hex import is_lowercase_hex


def is_git_commit_sha(value: object) -> bool:
    """Return whether value is one full lowercase SHA-1 Git object name."""
    return is_lowercase_hex(value, 40)
