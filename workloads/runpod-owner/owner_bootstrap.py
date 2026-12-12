"""Install a hash-locked wheelhouse and start an owner script inside a sandbox.

This program is executed only inside the isolated workload namespace. It has
no provider credentials and must never be invoked as a host-side sandbox.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

_NAME_VERSION = re.compile(r"([A-Za-z0-9][A-Za-z0-9_.-]{0,127})==([A-Za-z0-9][A-Za-z0-9.!+_-]{0,127})\Z")
_HASH = re.compile(r"--hash=sha256:[0-9a-f]{64}\Z")
_PART = re.compile(r"[A-Za-z0-9_.-]+\Z")


def valid_lock(text):
    if not isinstance(text, str) or not 1 <= len(text.encode("utf-8")) <= 65536:
        return False
    seen = set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        requirement, *hashes = line.split()
        match = _NAME_VERSION.fullmatch(requirement)
        if not match or not hashes or any(not _HASH.fullmatch(value) for value in hashes):
            return False
        name = re.sub(r"[-_.]+", "-", match.group(1)).lower()
        if name in seen:
            return False
        seen.add(name)
        if len(seen) > 128:
            return False
    return bool(seen)


def _relative(value, suffix):
    return (isinstance(value, str) and len(value) <= 240 and value.endswith(suffix) and
            not value.startswith("/") and all(part and part not in (".", "..") and _PART.fullmatch(part)
                                                for part in value.split("/")))


def resolve_arguments(values):
    # Match the shared training contract. The worker currently has no bound
    # input-checkpoint transport, so do not silently pass its placeholder.
    if '{input_checkpoint}' in values:
        raise ValueError('input_checkpoint_unavailable')
    return ['/output' if value == '{output_dir}' else value for value in values]


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if (sys.version_info[:2] != (3, 12) or not isinstance(args, list) or len(args) < 3 or args[2] != "--" or
            not _relative(args[0], ".lock") or not _relative(args[1], ".py") or
            len(args) > 19 or any(not isinstance(v, str) or not v or len(v.encode("utf-8")) > 256 or
                                  any(ord(c) < 32 or ord(c) == 127 for c in v) for v in args[3:])):
        raise ValueError("invalid_bootstrap_arguments")
    resolved_args = resolve_arguments(args[3:])
    lock = Path("/workspace").joinpath(*args[0].split("/"))
    entrypoint = Path("/workspace").joinpath(*args[1].split("/"))
    if (lock.is_symlink() or entrypoint.is_symlink() or not lock.is_file() or not entrypoint.is_file() or
            not 1 <= lock.stat().st_size <= 65536):
        raise ValueError("invalid_bootstrap_source")
    lock_text = lock.read_text(encoding="utf-8")
    if not valid_lock(lock_text):
        raise ValueError("invalid_dependency_lock")
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/tmp", "LANG": "C.UTF-8",
           "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1", "PYTHONUNBUFFERED": "1",
           "GPU_CONTROL_CHECKPOINT_DIR": "/output", "CUDA_VISIBLE_DEVICES": "0",
           "PIP_CONFIG_FILE": "/dev/null", "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PIP_NO_CACHE_DIR": "1"}
    subprocess.run([sys.executable, "-m", "pip", "install", "--no-index", "--no-deps", "--require-hashes",
                    "--only-binary=:all:", "--find-links=/wheelhouse", "--target=/tmp/dependencies", "-r", str(lock)],
                   env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   check=True)
    # Support ordinary imports from the repository root as well as from the
    # script's own directory; both remain inside the isolated namespace.
    env["PYTHONPATH"] = "/tmp/dependencies:/workspace"
    os.execve(sys.executable, [sys.executable, "-s", str(entrypoint), *resolved_args], env)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("OWNER_WORKLOAD_BOOTSTRAP_FAILED", file=sys.stderr)
        raise SystemExit(1)
