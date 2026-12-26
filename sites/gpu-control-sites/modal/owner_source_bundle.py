"""Build a bounded, commit-pinned source snapshot without executing it.

This is an offline staging primitive, not a provider execution interface.
The caller is responsible for repository authorization and private transport.
"""
import hashlib
import io
import os
import re
import shutil
import stat
import tempfile
import time
import zipfile
from pathlib import Path

from custom_training_source import stage_commit

MAX_SOURCE_BYTES = 64 * 1024 * 1024
MAX_SOURCE_FILES = 10000
MAX_ARCHIVE_BYTES = MAX_SOURCE_BYTES + 4 * 1024 * 1024


def _valid_bundle_path(name):
    return (isinstance(name, str) and bool(name) and len(name.encode('utf-8')) <= 4096 and
            '\\' not in name and all(part and part not in {'.', '..'} and
                                     all(ord(c) >= 32 for c in part) for part in name.split('/')))


def apply_owner_experiment_overlay(source, overlay):
    """Apply plan-bound metadata only to the caller's private staged copy."""
    if not isinstance(overlay, dict) or set(overlay) != {'manifest_json', 'lock_text'}:
        raise ValueError('invalid_experiment_overlay')
    manifest, lock = overlay['manifest_json'], overlay['lock_text']
    if (not isinstance(manifest, str) or not isinstance(lock, str) or
            not 1 <= len(manifest.encode('utf-8')) <= 8192 or not 1 <= len(lock.encode('utf-8')) <= 32768):
        raise ValueError('invalid_experiment_overlay')
    root = Path(source)
    target = root / '.gpu-control'
    if target.is_symlink() or target.exists() and not target.is_dir():
        raise ValueError('experiment_overlay_conflict')
    target.mkdir(mode=0o700, exist_ok=True)
    for name, value in (('experiment.json', manifest), ('generated-requirements.lock', lock)):
        path = target / name
        try:
            if path.is_symlink() or path.exists() and not path.is_file():
                raise ValueError('experiment_overlay_conflict')
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                os.close(fd)
                raise ValueError('experiment_overlay_conflict')
        except OSError:
            raise ValueError('experiment_overlay_conflict') from None
        with os.fdopen(fd, 'wb') as stream:
            stream.write(value.encode('utf-8'))
    return len(manifest.encode('utf-8')) + len(lock.encode('utf-8'))


def build_owner_source_bundle(repository, commit, *, max_source_bytes=MAX_SOURCE_BYTES, overlay=None):
    if type(max_source_bytes) is not int or not 1 <= max_source_bytes <= MAX_SOURCE_BYTES:
        raise ValueError('invalid_source_limit')
    with tempfile.TemporaryDirectory(prefix='gpu-control-bundle-') as temp:
        source = Path(temp) / 'source'
        staged = stage_commit(repository, commit, source, max_bytes=max_source_bytes,
                              max_files=MAX_SOURCE_FILES)
        extra = apply_owner_experiment_overlay(source, overlay) if overlay is not None else 0
        if staged['bytes'] + extra > max_source_bytes or staged['files'] + (2 if overlay is not None else 0) > MAX_SOURCE_FILES:
            raise ValueError('source_archive_limit_exceeded')
        output = io.BytesIO()
        # Stored entries avoid compression-ratio ambiguity and are reproducible
        # across hosts. Git archive staging rejects symlinks and special files.
        with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_STORED) as bundle:
            for path in sorted(source.rglob('*')):
                if path.is_file():
                    relative = path.relative_to(source).as_posix()
                    if not _valid_bundle_path(relative):
                        raise ValueError('unsafe_bundle')
                    info = zipfile.ZipInfo(relative, (1980, 1, 1, 0, 0, 0))
                    info.external_attr = 0o100600 << 16
                    bundle.writestr(info, path.read_bytes())
        archive = output.getvalue()
        if len(archive) > MAX_ARCHIVE_BYTES:
            raise ValueError('source_archive_limit_exceeded')
    return {'commit': staged['commit'], 'source_bytes': staged['bytes'] + extra,
            'archive_bytes': len(archive), 'sha256': hashlib.sha256(archive).hexdigest(),
            'archive': archive}


def check_deadline(deadline):
    if deadline is not None and time.monotonic() >= deadline:
        raise TimeoutError('owner_source_runtime_expired')


def extract_owner_source_bundle(archive, expected_sha256, destination, *, deadline=None):
    """Verify a bounded snapshot and materialize only regular relative files."""
    check_deadline(deadline)
    if (not isinstance(archive, bytes) or len(archive) > MAX_ARCHIVE_BYTES or
            not isinstance(expected_sha256, str) or
            re.fullmatch(r'[a-f0-9]{64}', expected_sha256) is None or
            hashlib.sha256(archive).hexdigest() != expected_sha256):
        raise ValueError('bundle_digest_mismatch')
    target = Path(destination)
    created = False
    completed = False
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
            entries = bundle.infolist()
            if not 1 <= len(entries) <= MAX_SOURCE_FILES:
                raise ValueError('unsafe_bundle')
            seen, total = set(), 0
            for entry in entries:
                check_deadline(deadline)
                name = entry.filename
                mode = entry.external_attr >> 16
                if (not _valid_bundle_path(name) or
                        name in seen or entry.is_dir() or entry.compress_type != zipfile.ZIP_STORED or
                        entry.flag_bits & ~0x800 or
                        stat.S_IFMT(mode) not in (0, stat.S_IFREG)):
                    raise ValueError('unsafe_bundle')
                seen.add(name)
                total += entry.file_size
                if total > MAX_SOURCE_BYTES:
                    raise ValueError('unsafe_bundle')
            target.mkdir(mode=0o700, parents=False, exist_ok=False)
            created = True
            for entry in entries:
                check_deadline(deadline)
                output = target.joinpath(*entry.filename.split('/'))
                output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with bundle.open(entry) as source, output.open('xb') as dest:
                    while True:
                        check_deadline(deadline)
                        chunk = source.read(65536)
                        if not chunk:
                            break
                        dest.write(chunk)
            check_deadline(deadline)
            completed = True
    finally:
        # Never remove an existing caller-owned destination; clean every
        # exceptional exit, including non-ZipFile exceptions and interrupts.
        if created and not completed:
            shutil.rmtree(target)
