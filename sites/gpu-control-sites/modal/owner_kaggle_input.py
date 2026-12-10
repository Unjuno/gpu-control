"""Read a run-bound source archive from a trusted Kaggle dataset mount.

The caller must bind the mount and expected digest to an authenticated plan.
This helper verifies content, not provider ownership, privacy, or isolation.
"""
import hashlib
import os
import re
import stat
from pathlib import Path

from owner_source_bundle import MAX_ARCHIVE_BYTES
from owner_source_runner import run_owner_source


def read_mounted_source_bundle(dataset_root, expected_sha256):
    if not isinstance(expected_sha256, str) or re.fullmatch(r'[a-f0-9]{64}', expected_sha256) is None:
        raise ValueError('invalid_source_digest')
    path = Path(dataset_root) / 'source.zip'
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 1 <= info.st_size <= MAX_ARCHIVE_BYTES:
            raise ValueError('invalid_source_bundle')
        data = stream.read(MAX_ARCHIVE_BYTES + 1)
        if len(data) != info.st_size or len(data) > MAX_ARCHIVE_BYTES:
            raise ValueError('invalid_source_bundle')
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError('source_bundle_digest_mismatch')
    return data


def run_mounted_owner_source(dataset_root, expected_sha256, entrypoint, runtime_python, *,
                             work_root, checkpoint_dir, runtime_seconds):
    """Run in a separately isolated worker, after verifying mounted bytes.

    This function alone does not establish provider identity, free quota,
    runtime isolation, dependency integrity, GPU use, or cleanup.
    """
    archive = read_mounted_source_bundle(dataset_root, expected_sha256)
    return run_owner_source(archive, expected_sha256, entrypoint, runtime_python,
                            work_root=work_root, checkpoint_dir=checkpoint_dir,
                            runtime_seconds=runtime_seconds)
