"""One-shot upload of an already assembled owner-bound Kaggle dataset.

The caller authenticates the owner and plan, binds the Kaggle account, protects
the staging directory and provides an atomic claim store that outlives the
dataset and any possible replay. A time-limited cache is not sufficient. This helper
never retries an upload whose outcome may be unknown and never starts a kernel.
"""
import json
import re
import tempfile
from pathlib import Path

from owner_kaggle_input import copy_mounted_wheelhouse, read_mounted_source_bundle
from owner_kaggle_metadata import OWNER_KAGGLE_RECOVERY_MAX_BYTES, OWNER_KAGGLE_SOURCE_BUNDLE, make_owner_dataset_metadata


def upload_owner_dataset(*, owner, run_id, fingerprint, source_sha256, wheelhouse_sha256, stage,
                         store, runner=None, verify):
    metadata = make_owner_dataset_metadata(owner, run_id)
    if any(not isinstance(value, str) or re.fullmatch(r'[a-f0-9]{64}', value) is None
            for value in (fingerprint, source_sha256, wheelhouse_sha256)):
        raise ValueError('invalid_upload_binding')
    key = 'owner-kaggle-dataset:' + run_id
    if runner is None:
        if store.get(key) is not None:
            # Recovery never needs stage files, scratch space, or another send.
            def no_send(_):
                raise ValueError('upload_retry_forbidden')
            return upload_owner_dataset(owner=owner, run_id=run_id, fingerprint=fingerprint,
                source_sha256=source_sha256, wheelhouse_sha256=wheelhouse_sha256, stage=stage,
                store=store, runner=no_send, verify=verify)
        # No default runner is available. An arbitrary supplied callable does
        # not prove isolation: the caller must enforce worker isolation and
        # hold the durable D1 sending claim before invoking this helper.
        raise ValueError('upload_isolation_unavailable')
    binding = {'dataset_id': metadata['id'], 'fingerprint': fingerprint, 'source_sha256': source_sha256,
               'wheelhouse_sha256': wheelhouse_sha256}
    record = store.get(key)
    inserted = False
    if record is None:
        # Only a new attempt needs the trusted stage. Recovery uses the durable
        # binding and never requires recreating or re-uploading input files.
        stage = Path(stage)
        if stage.is_symlink() or not stage.is_dir():
            raise ValueError('invalid_upload_stage')
        metadata_file = stage / 'dataset-metadata.json'
        if metadata_file.is_symlink() or not metadata_file.is_file() or metadata_file.stat().st_size > 4096:
            raise ValueError('invalid_upload_stage')
        try:
            contents = json.loads(metadata_file.read_text(encoding='utf-8'))
        except (ValueError, OSError, UnicodeDecodeError) as exc:
            raise ValueError('invalid_upload_stage') from exc
        if contents != metadata:
            raise ValueError('invalid_upload_stage')
        source = read_mounted_source_bundle(stage, source_sha256)
        inserted = store.put(key, {**binding, 'state': 'claimed'}, skip_if_exists=True)
        record = {**binding, 'state': 'claimed'} if inserted else store.get(key)
    if not isinstance(record, dict) or any(record.get(k) != v for k, v in binding.items()):
        raise ValueError('upload_identity_conflict')
    if not inserted and record.get('state') == 'preflight_blocked':
        return {'state': 'blocked', 'dataset_id': metadata['id']}
    if not inserted and record.get('state') not in {'uploaded', 'verified'}:
        return {'state': 'uncertain', 'dataset_id': metadata['id']}
    if inserted:
        attempted = False
        try:
            # Upload from a fresh private snapshot made only of verified wheels,
            # source and generated metadata. No untrusted process may share the
            # control worker's UID while this directory is in use.
            with tempfile.TemporaryDirectory(prefix='gpu-control-kaggle-upload-') as temporary:
                upload = Path(temporary) / 'dataset'
                copy_mounted_wheelhouse(stage, wheelhouse_sha256, upload)
                # Recheck old stages too; never send data that cannot fit the
                # recovery transfer cap. The snapshot contains verified files.
                if len(source) + sum(path.stat().st_size for path in upload.iterdir()) > OWNER_KAGGLE_RECOVERY_MAX_BYTES:
                    raise ValueError('dataset_recovery_limit_exceeded')
                (upload / OWNER_KAGGLE_SOURCE_BUNDLE).write_bytes(source)
                (upload / 'dataset-metadata.json').write_text(json.dumps(metadata, sort_keys=True), encoding='utf-8')
                attempted = True
                result = runner(('kaggle', 'datasets', 'create', '-p', str(upload)))
            if result.returncode != 0:
                return {'state': 'uncertain', 'dataset_id': metadata['id']}
            store.put(key, {**binding, 'state': 'uploaded'})
        except Exception:
            if not attempted:
                try:
                    store.put(key, {**binding, 'state': 'preflight_blocked'})
                    return {'state': 'blocked', 'dataset_id': metadata['id']}
                except Exception:
                    pass
            return {'state': 'uncertain', 'dataset_id': metadata['id']}
    try:
        observed = verify(owner, run_id)
        if (not isinstance(observed, dict) or observed.get('dataset_id') != metadata['id'] or
                observed.get('private') is not True or observed.get('status') != 'ready' or
                type(observed.get('version')) is not int or observed['version'] < 1):
            return {'state': 'verification_pending', 'dataset_id': metadata['id']}
        version_key = key + ':version'
        version_claim = {**binding, 'version': observed['version']}
        pinned = store.put(version_key, version_claim, skip_if_exists=True)
        if not pinned and store.get(version_key) != version_claim:
            return {'state': 'uncertain', 'dataset_id': metadata['id']}
        store.put(key, {**binding, 'state': 'verified', 'version': observed['version']})
    except Exception:
        return {'state': 'verification_pending', 'dataset_id': metadata['id']}
    return {'state': 'verified', 'dataset_id': metadata['id'], 'version': observed['version']}
