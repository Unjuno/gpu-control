"""Install a hash-locked wheelhouse and start an owner script inside a sandbox.

This program is executed only inside the isolated workload namespace. It has
no provider credentials and must never be invoked as a host-side sandbox.
"""

import os
import json
import re
import subprocess
import sys
from pathlib import Path

_NAME_VERSION = re.compile(r"([A-Za-z0-9][A-Za-z0-9_.-]{0,127})==([A-Za-z0-9][A-Za-z0-9.!+_-]{0,127})\Z")
_HASH = re.compile(r"--hash=sha256:[0-9a-f]{64}\Z")
NO_WHEELS = b'# no additional wheels\n'
GENERATED_LOCK = '.gpu-control/generated-requirements.lock'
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


def validate_profile(entrypoint, profile):
    if not isinstance(profile, dict) or set(profile) - {'pythonpath', 'entrypoint_module'}:
        raise ValueError('invalid_execution_profile')
    paths = profile.get('pythonpath', [])
    module = profile.get('entrypoint_module')
    if (not isinstance(paths, list) or len(paths) > 4 or ('pythonpath' in profile and not paths) or
            any(not isinstance(value, str) or len(value) > 240 or value != '.' and
                any(not part or part in ('.', '..') or _PART.fullmatch(part) is None for part in value.split('/'))
                for value in paths) or
            len(set(paths)) != len(paths) or
            ('entrypoint_module' in profile and (not isinstance(module, str) or len(module) > 240 or
                re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*', module) is None))):
        raise ValueError('invalid_execution_profile')
    if module is not None:
        relative = module.replace('.', '/') + '.py'
        if entrypoint not in [relative if root == '.' else root + '/' + relative for root in ['.', *paths]]:
            raise ValueError('invalid_execution_profile')
    return paths, module


def resolve_profile(workspace, entrypoint, profile):
    paths, module = validate_profile(entrypoint, profile)
    roots = [workspace]
    for relative in paths:
        candidate = workspace if relative == '.' else workspace.joinpath(*relative.split('/'))
        if candidate.resolve(strict=True) != candidate or not candidate.is_dir():
            raise ValueError('invalid_execution_profile')
        if candidate not in roots:
            roots.append(candidate)
    if module is not None:
        relative = Path(*module.split('.'))
        target = workspace.joinpath(*entrypoint.split('/'))
        selected = None
        for index, root in enumerate(roots):
            source = root / relative.with_suffix('.py')
            package = root / relative / '__init__.py'
            if source.exists() or package.exists():
                if package.exists() or source.resolve(strict=True) != target:
                    raise ValueError('invalid_execution_profile')
                first = module.split('.')[0]
                if any((prior / first).exists() or (prior / (first + '.py')).exists() for prior in roots[:index]):
                    raise ValueError('invalid_execution_profile')
                parts = module.split('.')[:-1]
                if any(root.joinpath(*parts[:i]).with_suffix('.py').exists() for i in range(1, len(parts) + 1)):
                    raise ValueError('invalid_execution_profile')
                if any(not (root.joinpath(*parts[:i]) / '__init__.py').is_file() for i in range(1, len(parts) + 1)):
                    raise ValueError('invalid_execution_profile')
                selected = source
                break
        if selected is None:
            raise ValueError('invalid_execution_profile')
    return roots, module


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if (sys.version_info[:2] != (3, 12) or not isinstance(args, list) or len(args) < 3 or
            not _relative(args[0], ".lock") or not _relative(args[1], ".py")):
        raise ValueError("invalid_bootstrap_arguments")
    profile, separator = ({}, 2) if args[2] == '--' else (json.loads(args[2]), 3)
    if (len(args) <= separator or args[separator] != '--' or len(args) > separator + 17 or
            any(not isinstance(v, str) or not v or len(v.encode('utf-8')) > 256 or
                any(ord(c) < 32 or ord(c) == 127 for c in v) for v in args[separator+1:])):
        raise ValueError('invalid_bootstrap_arguments')
    resolved_args = resolve_arguments(args[separator+1:])
    lock = Path("/workspace").joinpath(*args[0].split("/"))
    entrypoint = Path("/workspace").joinpath(*args[1].split("/"))
    if (lock.is_symlink() or entrypoint.is_symlink() or not lock.is_file() or not entrypoint.is_file() or
            not 1 <= lock.stat().st_size <= 65536):
        raise ValueError("invalid_bootstrap_source")
    raw = lock.read_bytes()
    standalone = raw == NO_WHEELS
    if standalone:
        if args[0] != GENERATED_LOCK or profile or resolved_args or any(Path('/wheelhouse').iterdir()):
            raise ValueError('invalid_dependency_lock')
    elif not valid_lock(raw.decode('utf-8')):
        raise ValueError("invalid_dependency_lock")
    roots, module = resolve_profile(Path('/workspace'), args[1], profile)
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/tmp", "LANG": "C.UTF-8",
           "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1", "PYTHONUNBUFFERED": "1",
           "GPU_CONTROL_CHECKPOINT_DIR": "/output", "CUDA_VISIBLE_DEVICES": "0",
           "PIP_CONFIG_FILE": "/dev/null", "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PIP_NO_CACHE_DIR": "1"}
    if standalone:
        # No site-packages, pip, package index or unverified installation.
        env["PYTHONPATH"] = "/workspace"
        os.execve(sys.executable, [sys.executable, "-S", str(entrypoint)], env)
        return
    subprocess.run([sys.executable, "-m", "pip", "install", "--no-index", "--no-deps", "--require-hashes",
                    "--only-binary=:all:", "--find-links=/wheelhouse", "--target=/tmp/dependencies", "-r", str(lock)],
                   env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   check=True)
    # Support ordinary imports from the repository root as well as from the
    # script's own directory; both remain inside the isolated namespace.
    env["PYTHONPATH"] = ':'.join([*(str(root) for root in roots), '/tmp/dependencies'])
    executable = ['-m', module] if module is not None else [str(entrypoint)]
    os.execve(sys.executable, [sys.executable, "-s", *executable, *resolved_args], env)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("OWNER_WORKLOAD_BOOTSTRAP_FAILED", file=sys.stderr)
        raise SystemExit(1)
