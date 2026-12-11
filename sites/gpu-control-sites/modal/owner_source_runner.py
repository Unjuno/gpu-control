"""Execute a verified source snapshot inside a caller-provided isolation boundary.

Not a sandbox: the caller must isolate the workload from credentials, other
runs and network, and must supply a trusted Python runtime and bounded plan.
"""
import re
import tempfile
import time
from pathlib import Path

from custom_training_process import run_command
from owner_source_bundle import extract_owner_source_bundle


def run_owner_source(archive, expected_sha256, entrypoint, runtime_python, *, work_root, checkpoint_dir,
                     runtime_seconds, deadline=None, input_checkpoint=None):
    if type(runtime_seconds) is not int or not 1 <= runtime_seconds <= 3600:
        raise ValueError('invalid_runtime')
    own_deadline = time.monotonic() + runtime_seconds
    deadline = own_deadline if deadline is None else min(deadline, own_deadline)
    if (not isinstance(entrypoint, str) or len(entrypoint) > 240 or not entrypoint.endswith('.py') or
            any(re.fullmatch(r'[A-Za-z0-9_.-]+', part) is None or part in {'.', '..'}
                for part in entrypoint.split('/'))):
        raise ValueError('invalid_entrypoint')
    root = Path(work_root).resolve(strict=True)
    checkpoint = Path(checkpoint_dir).resolve(strict=True)
    # Preserve venv/bin/python: resolving its symlink would select system
    # Python and bypass the isolated, hash-locked environment.
    python = Path(runtime_python)
    if not python.is_absolute() or not root.is_dir() or not checkpoint.is_dir() or not python.is_file():
        raise ValueError('invalid_runtime')
    if input_checkpoint is not None:
        candidate = Path(input_checkpoint)
        try:
            if not candidate.is_absolute() or not candidate.resolve(strict=True).is_relative_to(root):
                raise ValueError('invalid_input_checkpoint')
        except OSError as exc:
            raise ValueError('invalid_input_checkpoint') from exc
    with tempfile.TemporaryDirectory(prefix='gpu-control-owner-', dir=root) as temporary:
        source = Path(temporary) / 'source'
        extract_owner_source_bundle(archive, expected_sha256, source, deadline=deadline)
        target = source.joinpath(*entrypoint.split('/'))
        if not target.is_file() or not target.resolve(strict=True).is_relative_to(source):
            raise ValueError('invalid_entrypoint')
        if checkpoint == source or checkpoint.is_relative_to(source) or source.is_relative_to(checkpoint):
            raise ValueError('invalid_checkpoint_directory')
        remaining = int(deadline - time.monotonic())
        if remaining < 1:
            raise TimeoutError('owner_source_runtime_expired')
        return run_command([str(python), str(target)], source, remaining,
                           checkpoint_dir=checkpoint, output_limit=8192,
                           **({'input_checkpoint':input_checkpoint} if input_checkpoint is not None else {}))
