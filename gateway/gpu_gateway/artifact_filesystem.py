"""Read-only identity and free-space probes for the artifact filesystem."""
from __future__ import annotations

import os
from pathlib import Path


def dedicated_filesystem_issue(path: Path) -> str | None:
    """Return the shared mount/path failure reason, if the root is not usable."""
    if path.is_symlink():
        return "symlink"
    if not path.is_dir():
        return "not_directory"
    try:
        if path.stat().st_dev == path.parent.stat().st_dev:
            return "not_dedicated_filesystem"
    except OSError:
        return "probe_failed"
    return None


def available_bytes(path: Path) -> int:
    """Return unprivileged available bytes on an already validated mount."""
    usage = os.statvfs(path)
    return usage.f_bavail * usage.f_frsize
