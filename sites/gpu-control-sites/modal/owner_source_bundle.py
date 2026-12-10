"""Build a bounded, commit-pinned source snapshot without executing it.

This is an offline staging primitive, not a provider execution interface.
The caller is responsible for repository authorization and private transport.
"""
import hashlib
import io
import tempfile
import zipfile
from pathlib import Path

from custom_training_source import stage_commit

MAX_SOURCE_BYTES = 64 * 1024 * 1024
MAX_SOURCE_FILES = 10000


def build_owner_source_bundle(repository, commit, *, max_source_bytes=MAX_SOURCE_BYTES):
    if type(max_source_bytes) is not int or not 1 <= max_source_bytes <= MAX_SOURCE_BYTES:
        raise ValueError('invalid_source_limit')
    with tempfile.TemporaryDirectory(prefix='gpu-control-bundle-') as temp:
        source = Path(temp) / 'source'
        staged = stage_commit(repository, commit, source, max_bytes=max_source_bytes,
                              max_files=MAX_SOURCE_FILES)
        output = io.BytesIO()
        # Stored entries avoid compression-ratio ambiguity and are reproducible
        # across hosts. Git archive staging rejects symlinks and special files.
        with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_STORED) as bundle:
            for path in sorted(source.rglob('*')):
                if path.is_file():
                    info = zipfile.ZipInfo(path.relative_to(source).as_posix(), (1980, 1, 1, 0, 0, 0))
                    info.external_attr = 0o100600 << 16
                    bundle.writestr(info, path.read_bytes())
        archive = output.getvalue()
    return {'commit': staged['commit'], 'source_bytes': staged['bytes'],
            'archive_bytes': len(archive), 'sha256': hashlib.sha256(archive).hexdigest(),
            'archive': archive}
