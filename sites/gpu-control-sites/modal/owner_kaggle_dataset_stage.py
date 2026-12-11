"""Create upload-ready private-run input files; does not call Kaggle."""
import hashlib
import json
import os
import re
import shutil
import stat
from pathlib import Path

from custom_training_dependencies import MAX_PACKAGES, MAX_WHEELHOUSE_BYTES
from owner_kaggle_metadata import OWNER_KAGGLE_RECOVERY_MAX_BYTES, make_owner_dataset_metadata
from owner_source_bundle import MAX_ARCHIVE_BYTES


def stage_owner_dataset(destination, owner, run_id, archive, source_sha256, wheelhouse, wheelhouse_sha256):
    metadata = make_owner_dataset_metadata(owner, run_id)
    if (not isinstance(archive, bytes) or not 1 <= len(archive) <= MAX_ARCHIVE_BYTES or
            not isinstance(source_sha256, str) or re.fullmatch(r'[a-f0-9]{64}', source_sha256) is None or
            hashlib.sha256(archive).hexdigest() != source_sha256):
        raise ValueError('source_bundle_digest_mismatch')
    if not isinstance(wheelhouse_sha256, str) or re.fullmatch(r'[a-f0-9]{64}', wheelhouse_sha256) is None:
        raise ValueError('invalid_wheelhouse_digest')
    # Pin the directory before listing/opening files so a renamed replacement
    # cannot redirect later reads to another directory.
    target, created, completed = Path(destination), False, False
    wheel_dir = os.open(wheelhouse, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        wheels = sorted(os.listdir(wheel_dir))
        if not 1 <= len(wheels) <= MAX_PACKAGES:
            raise ValueError('invalid_wheelhouse')
        target.mkdir(mode=0o700, parents=False, exist_ok=False)
        created = True
        (target / 'source.zip').write_bytes(archive)
        (target / 'dataset-metadata.json').write_text(json.dumps(metadata, sort_keys=True) + '\n', encoding='utf-8')
        total, hashes = 0, []
        for wheel in wheels:
            if re.fullmatch(r'[A-Za-z0-9_.+-]{1,251}\.whl', wheel) is None:
                raise ValueError('invalid_wheelhouse')
            fd = os.open(wheel, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=wheel_dir)
            with os.fdopen(fd, 'rb') as src:
                info = os.fstat(src.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_size < 1:
                    raise ValueError('invalid_wheelhouse')
                digest, size = hashlib.sha256(), 0
                with (target / wheel).open('xb') as out:
                    while chunk := src.read(1024 * 1024):
                        size += len(chunk)
                        total += len(chunk)
                        if total > MAX_WHEELHOUSE_BYTES or total + len(archive) > OWNER_KAGGLE_RECOVERY_MAX_BYTES or size > info.st_size:
                            raise ValueError('wheelhouse_too_large')
                        digest.update(chunk)
                        out.write(chunk)
                if size != info.st_size:
                    raise ValueError('wheelhouse_changed')
                hashes.append(digest.hexdigest())
        actual = hashlib.sha256('\n'.join(sorted(hashes)).encode('ascii')).hexdigest()
        if actual != wheelhouse_sha256:
            raise ValueError('wheelhouse_digest_mismatch')
        completed = True
        return {'dataset_id': metadata['id'], 'source_sha256': source_sha256,
                'wheelhouse_sha256': actual, 'wheelhouse_bytes': total, 'wheelhouse_packages': len(wheels)}
    finally:
        os.close(wheel_dir)
        if created and not completed:
            shutil.rmtree(target)
