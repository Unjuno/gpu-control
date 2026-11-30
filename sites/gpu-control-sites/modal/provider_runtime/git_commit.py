"""Syntax for immutable Git commit identifiers used by the Modal runtime."""
from __future__ import annotations

import re


GIT_COMMIT_SHA_PATTERN = r"[0-9a-f]{40}"
GIT_COMMIT_SHA_RE = re.compile(GIT_COMMIT_SHA_PATTERN)


def is_git_commit_sha(value: object) -> bool:
    """Return whether value is one full lowercase SHA-1 Git object name."""
    return isinstance(value, str) and GIT_COMMIT_SHA_RE.fullmatch(value) is not None
