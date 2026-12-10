"""Execute a verified source snapshot inside a caller-provided isolation boundary.

Not a sandbox: the caller must isolate the workload from credentials, other
runs and network, and must supply a trusted Python runtime and bounded plan.
"""
import re
import tempfile
from pathlib import Path

from custom_training_process import run_command
from owner_source_bundle import extract_owner_source_bundle


def run_owner_source(archive, expected_sha256, entrypoint, runtime_python, *, work_root, checkpoint_dir, runtime_seconds):
    if (not isinstance(entrypoint, str) or len(entrypoint) > 240 or not entrypoint.endswith('.py') or
            any(re.fullmatch(r'[A-Za-z0-9_.-]+', part) is None or part in {'.', '..'}
                for part in entrypoint.split('/'))):
        raise ValueError('invalid_entrypoint')
    root = Path(work_root).resolve(strict=True)
    checkpoint = Path(checkpoint_dir).resolve(strict=True)
    python = Path(runtime_python).resolve(strict=True)
    if not root.is_dir() or not checkpoint.is_dir() or not python.is_file():
        raise ValueError('invalid_runtime')
    with tempfile.TemporaryDirectory(prefix='gpu-control-owner-', dir=root) as temporary:
        source = Path(temporary) / 'source'
        extract_owner_source_bundle(archive, expected_sha256, source)
        target = source.joinpath(*entrypoint.split('/'))
        if not target.is_file() or not target.resolve(strict=True).is_relative_to(source):
            raise ValueError('invalid_entrypoint')
        if checkpoint == source or checkpoint.is_relative_to(source) or source.is_relative_to(checkpoint):
            raise ValueError('invalid_checkpoint_directory')
        return run_command([str(python), str(target)], source, runtime_seconds, checkpoint_dir=checkpoint)
