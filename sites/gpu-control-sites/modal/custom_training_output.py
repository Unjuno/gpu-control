"""Only the trusted supervisor may publish a bounded run snapshot to the Volume."""
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile


MAX_BYTES = 1024 ** 3
MAX_FILES = 16
MAX_DIRECTORIES = 64
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def protect_volume(root):
    """Require the empty, run-specific mount prepared by the trusted stager."""
    if os.geteuid() != 0:
        raise ValueError("output_privileges")
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
        raise ValueError("output_mount")
    root.chmod(0o700)
    if stat.S_IMODE(root.lstat().st_mode) != 0o700:
        raise ValueError("output_permissions")
    with os.scandir(root) as entries:
        marker = next(entries, None)
        if (marker is None or marker.name != ".gpu-control-run" or next(entries, None) is not None or
                not marker.is_file(follow_symlinks=False) or marker.stat(follow_symlinks=False).st_size):
            raise ValueError("output_not_empty")


def scratch_over_limit(root):
    """Early stop on overflow. The publisher enforces limits independently."""
    files = directories = size = 0

    def visit(fd):
        nonlocal files, directories, size
        with os.scandir(fd) as entries:
            for entry in entries:
                info = entry.stat(follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    directories += 1
                    if directories > MAX_DIRECTORIES:
                        return True
                    child = os.open(entry.name, DIRECTORY, dir_fd=fd)
                    try:
                        if visit(child):
                            return True
                    finally:
                        os.close(child)
                elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                    files += 1
                    size += info.st_size
                    if files > MAX_FILES or size > MAX_BYTES:
                        return True
                else:
                    return True
        return False

    try:
        fd = os.open(root, DIRECTORY)
        try:
            return visit(fd)
        finally:
            os.close(fd)
    except FileNotFoundError:
        # A temporary file can disappear during a legitimate atomic rename.
        # The final manifest copy is always independently bounded.
        return False
    except OSError:
        return True


def _copy_verified(root_fd, private, relative, record):
    """Keep every component pinned and never follow a workload symlink."""
    *parents, name = relative.split("/")
    parent = os.dup(root_fd)
    try:
        for part in parents:
            child = os.open(part, DIRECTORY, dir_fd=parent)
            os.close(parent)
            parent = child
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    finally:
        os.close(parent)
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(source.fileno())
        remaining = record["size_bytes"]
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size != remaining:
            raise ValueError("output_changed")
        dest = private / relative
        dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        digest = hashlib.sha256()
        with dest.open("xb") as sink:
            while remaining:
                chunk = source.read(min(remaining, 1024 * 1024))
                if not chunk:
                    raise ValueError("output_changed")
                digest.update(chunk)
                sink.write(chunk)
                remaining -= len(chunk)
        if source.read(1) or digest.hexdigest() != record["sha256"]:
            raise ValueError("output_changed")


def publish_snapshot(scratch, root, result):
    """Promote only independently rehashed, declared files. Never copy a tree."""
    outputs = [(name, result.get(key), limit) for name, key, limit in (
        ("checkpoint.pt", "checkpoint", MAX_BYTES), ("metrics.json", "metrics", 8192))
        if result.get(key) is not None]
    artifacts = result.get("artifacts", [])
    if not isinstance(artifacts, list) or len(artifacts) > MAX_FILES - 2:
        raise ValueError("output_count")
    for artifact in artifacts:
        name = artifact.get("path")
        if (not isinstance(name, str) or len(name) > 1024 or not name.startswith("artifacts/") or
                any(p in {".", ".."} or not re.fullmatch(r"[A-Za-z0-9_.-]+", p) for p in name.split("/"))):
            raise ValueError("output_path")
        outputs.append((name, artifact, 256 * 1024 ** 2))
    parents, names = set(), set()
    total = artifact_bytes = 0
    for name, record, limit in outputs:
        size = record.get("size_bytes")
        if (type(size) is not int or not 0 < size <= limit or name in names or
                not re.fullmatch("[a-f0-9]{64}", record.get("sha256", ""))):
            raise ValueError("output_manifest")
        total += size
        if name.startswith("artifacts/"):
            artifact_bytes += size
        names.add(name)
        parents.update(Path(name).parents)
        if total > MAX_BYTES or artifact_bytes > 512 * 1024 ** 2 or len(parents) > MAX_DIRECTORIES + 1:
            raise ValueError("output_limit")
    if not outputs:
        return
    if (root / "checkpoint").exists():
        raise ValueError("output_exists")
    fd = os.open(scratch, DIRECTORY)
    try:
        with tempfile.TemporaryDirectory(prefix=".publishing-", dir=root) as private:
            for name, record, _ in outputs:
                _copy_verified(fd, Path(private), name, record)
            Path(private).rename(root / "checkpoint")
    finally:
        os.close(fd)
