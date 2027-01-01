"""Make at most one push attempt per durable claim after dataset verification.

This is not a public route. The caller must establish owner authorization,
quota, free-only policy, immutable plan/image binding, trusted worker isolation,
and a durable atomic claim that outlives all possible run replay.
Kaggle's existence check and push are not atomic. The caller must also exclude
other writers to the random run-specific slug or establish a provider-side
create-only mechanism; a later version only detects a collision after the push.
"""
import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path

from owner_kaggle_metadata import make_owner_kaggle_metadata


def _read_regular(path, limit, *, dir_fd=None):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 1 <= info.st_size <= limit:
            raise ValueError('invalid_kernel_stage')
        data = stream.read(limit + 1)
        if len(data) != info.st_size:
            raise ValueError('invalid_kernel_stage')
        return data


def submit_owner_kernel(*, owner, run_id, fingerprint, accelerator, runtime_seconds,
                        runner_sha256, dataset_version, stage, store, runner, verify_dataset, verify_absent):
    metadata = make_owner_kaggle_metadata(owner, run_id, accelerator)
    if (any(not isinstance(value, str) or re.fullmatch(r'[a-f0-9]{64}', value) is None
            for value in (fingerprint, runner_sha256)) or
            type(runtime_seconds) is not int or not 1 <= runtime_seconds <= 3600 or
            type(dataset_version) is not int or dataset_version < 1):
        raise ValueError('invalid_kernel_binding')
    key = 'owner-kaggle-kernel:' + run_id
    binding = {'kernel_id': metadata['id'], 'fingerprint': fingerprint, 'runner_sha256': runner_sha256,
               'dataset_id': metadata['dataset_sources'][0], 'dataset_version': dataset_version,
               'runtime_seconds': runtime_seconds, 'accelerator': accelerator}
    record = store.get(key)
    inserted = False
    if record is None:
        stage = Path(stage)
        if stage.is_symlink() or not stage.is_dir():
            raise ValueError('invalid_kernel_stage')
        code = _read_regular(stage / 'runner.py', 2 * 1024 * 1024)
        metadata_bytes = _read_regular(stage / 'kernel-metadata.json', 8192)
        try:
            parsed = json.loads(metadata_bytes)
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValueError('invalid_kernel_stage') from exc
        if parsed != metadata or hashlib.sha256(code).hexdigest() != runner_sha256:
            raise ValueError('invalid_kernel_stage')
        inserted = store.put(key, {**binding, 'state': 'claimed'}, skip_if_exists=True)
        record = {**binding, 'state': 'claimed'} if inserted else store.get(key)
    if not isinstance(record, dict) or any(record.get(k) != v for k, v in binding.items()):
        raise ValueError('kernel_identity_conflict')
    if not inserted:
        if record.get('state') == 'submitted' and type(record.get('version')) is int:
            return {'state': 'submitted', 'kernel_id': metadata['id'], 'version': record['version']}
        if record.get('state') == 'preflight_blocked':
            return {'state': 'blocked', 'kernel_id': metadata['id']}
        return {'state': 'uncertain', 'kernel_id': metadata['id']}
    attempted = False
    try:
        observed = verify_dataset(owner, run_id)
        if (not isinstance(observed, dict) or observed.get('dataset_id') != binding['dataset_id'] or
                observed.get('private') is not True or observed.get('status') != 'ready' or
                observed.get('version') != dataset_version or type(observed.get('version')) is not int):
            store.put(key, {**binding, 'state': 'preflight_blocked'})
            return {'state': 'blocked', 'kernel_id': metadata['id']}
        if verify_absent(metadata['id']) is not True:
            store.put(key, {**binding, 'state': 'preflight_blocked'})
            return {'state': 'blocked', 'kernel_id': metadata['id']}
        with tempfile.TemporaryDirectory(prefix='gpu-control-kaggle-kernel-') as temporary:
            target = Path(temporary)
            (target / 'runner.py').write_bytes(code)
            (target / 'kernel-metadata.json').write_text(json.dumps(metadata, sort_keys=True), encoding='utf-8')
            attempted = True
            result = runner(('kaggle', 'kernels', 'push', '-p', temporary, '--accelerator', accelerator,
                             '--timeout', str(runtime_seconds)))
        if result.returncode != 0:
            return {'state': 'uncertain', 'kernel_id': metadata['id']}
        match = re.search(r'\bKernel version ([1-9][0-9]*) successfully pushed\b', result.stdout)
        # A later version detects a collision after push; it cannot prevent one.
        if not match or int(match.group(1)) != 1:
            return {'state': 'uncertain', 'kernel_id': metadata['id']}
        store.put(key, {**binding, 'state': 'submitted', 'version': 1})
    except Exception:
        if not attempted:
            try:
                store.put(key, {**binding, 'state': 'preflight_blocked'})
                return {'state': 'blocked', 'kernel_id': metadata['id']}
            except Exception:
                pass
        return {'state': 'uncertain', 'kernel_id': metadata['id']}
    return {'state': 'submitted', 'kernel_id': metadata['id'], 'version': 1}
