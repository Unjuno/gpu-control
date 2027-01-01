"""Verify a downloaded Kaggle dataset archive as untrusted bytes.

Callers must obtain an owner-authorized, private exact dataset version using a
resource-limited downloader. This function neither downloads nor proves the
provider identity, visibility, version, or GPU execution.
"""
import hashlib
import os
import re
import stat
import time
import zipfile

from custom_training_dependencies import MAX_PACKAGES, MAX_WHEELHOUSE_BYTES
from owner_kaggle_metadata import (make_owner_dataset_metadata, OWNER_KAGGLE_SOURCE_BUNDLE,
                                   OWNER_KAGGLE_LEGACY_SOURCE_BUNDLE)
from owner_source_bundle import MAX_ARCHIVE_BYTES

MAX_DATASET_ZIP_BYTES = MAX_WHEELHOUSE_BYTES + MAX_ARCHIVE_BYTES + 16 * 1024 * 1024


def _check_deadline(deadline):
    if not isinstance(deadline, (int, float)) or isinstance(deadline, bool) or not 0 < deadline - time.monotonic() <= 3600:
        raise TimeoutError('dataset_verification_deadline')


def verify_dataset_archive(path, *, source_sha256, wheelhouse_sha256, deadline):
    _check_deadline(deadline)
    if any(not isinstance(value, str) or re.fullmatch(r'[a-f0-9]{64}', value) is None
           for value in (source_sha256, wheelhouse_sha256)):
        raise ValueError('invalid_dataset_binding')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 1 <= info.st_size <= MAX_DATASET_ZIP_BYTES:
            raise ValueError('invalid_dataset_archive')
        with zipfile.ZipFile(stream) as archive:
            entries = archive.infolist()
            names = [entry.filename for entry in entries]
            source_names = set(names) & {OWNER_KAGGLE_SOURCE_BUNDLE, OWNER_KAGGLE_LEGACY_SOURCE_BUNDLE}
            if (not 1 <= len(entries) <= MAX_PACKAGES + 1 or len(names) != len(set(names)) or
                    len(source_names) != 1):
                raise ValueError('invalid_dataset_archive')
            source_name = source_names.pop()
            total_wheels, wheel_hashes, source_hash = 0, [], None
            for entry in entries:
                _check_deadline(deadline)
                name = entry.filename
                mode = entry.external_attr >> 16
                if (entry.is_dir() or stat.S_IFMT(mode) not in (0, stat.S_IFREG) or
                        entry.flag_bits & 1 or
                        (name != source_name and re.fullmatch(r'[A-Za-z0-9_.+-]{1,251}\.whl', name) is None)):
                    raise ValueError('invalid_dataset_archive')
                limit = MAX_ARCHIVE_BYTES if name == source_name else MAX_WHEELHOUSE_BYTES - total_wheels
                if not 1 <= entry.file_size <= limit:
                    raise ValueError('invalid_dataset_archive')
                digest, size = hashlib.sha256(), 0
                with archive.open(entry) as item:
                    while chunk := item.read(1024 * 1024):
                        _check_deadline(deadline)
                        size += len(chunk)
                        if size > limit or size > entry.file_size:
                            raise ValueError('invalid_dataset_archive')
                        digest.update(chunk)
                if size != entry.file_size:
                    raise ValueError('invalid_dataset_archive')
                if name == source_name:
                    source_hash = digest.hexdigest()
                else:
                    total_wheels += size
                    wheel_hashes.append(digest.hexdigest())
            combined = hashlib.sha256('\n'.join(sorted(wheel_hashes)).encode('ascii')).hexdigest()
            if source_hash != source_sha256 or combined != wheelhouse_sha256:
                raise ValueError('dataset_content_mismatch')
            _check_deadline(deadline)
            return {'source_sha256': source_hash, 'wheelhouse_sha256': combined,
                    'wheelhouse_bytes': total_wheels, 'wheelhouse_packages': len(wheel_hashes)}


def verify_private_dataset_contents(*, owner, run_id, version, source_sha256, wheelhouse_sha256, deadline,
                                    verify_private, download_exact):
    """Compose identity and byte checks; downloader is trusted and bounded by caller.

    The trusted downloader must fetch the exact ``owner/slug/version`` reference
    into a private, quota-limited location without unpacking it. Identity is
    checked both before and after the download to detect changed visibility or
    current version. Exceptions are handled and redacted by the caller.
    """
    dataset = make_owner_dataset_metadata(owner, run_id)['id']
    if type(version) is not int or version < 1:
        raise ValueError('invalid_dataset_version')
    def check():
        value = verify_private(owner, run_id)
        return (isinstance(value, dict) and value.get('dataset_id') == dataset and
                value.get('private') is True and value.get('status') == 'ready' and
                type(value.get('version')) is int and value['version'] == version)
    if not check():
        raise ValueError('dataset_not_verified')
    _check_deadline(deadline)
    path = download_exact(f'{dataset}/{version}')
    verified = verify_dataset_archive(path, source_sha256=source_sha256, wheelhouse_sha256=wheelhouse_sha256,
                                      deadline=deadline)
    if not check():
        raise ValueError('dataset_not_verified')
    return {'state': 'verified', 'dataset_id': dataset, 'private': True, 'status': 'ready',
            'version': version, 'binding_verified': True, **verified}
