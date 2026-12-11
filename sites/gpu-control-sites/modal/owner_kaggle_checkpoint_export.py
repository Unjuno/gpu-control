"""Copy an owner-bound Kaggle checkpoint to private immutable Hub storage.

Internal primitive only. A trusted caller must authenticate the owner, bind the
saved run, plan, receipt and descriptor, reserve cost, enforce a hard deadline
and private scratch quota, and recover ambiguous uploads without resubmission.
This does not start a GPU job or establish GPU usage or resource cleanup.
"""
import hashlib
import re
import tempfile
import time
from pathlib import Path

from owner_kaggle_chunk_readback import PAGE_BYTES, validate_chunk_binding
from owner_kaggle_output_readback import _list_allowed_urls, _terminal_status


def export_owner_kaggle_checkpoint(api, *, owner, run_id, version, descriptor,
                                   source_sha, artifact_store, repo_id, scratch_root,
                                   observe_exact, deadline, fetch=None):
    declared_size = descriptor.get('size_bytes') if isinstance(descriptor, dict) else None
    page_size = min(PAGE_BYTES, declared_size) if type(declared_size) is int and declared_size > 0 else 0
    ref, name, size, expected, _ = validate_chunk_binding(owner=owner, run_id=run_id,
        version=version, artifact_paths=[], descriptor=descriptor, offset=0,
        max_bytes=page_size,
        internal_page=True)
    if (name != 'checkpoint/checkpoint.pt' or not isinstance(source_sha, str) or
            re.fullmatch(r'[a-f0-9]{40}', source_sha) is None or
            not isinstance(deadline, (int, float)) or isinstance(deadline, bool) or
            not hasattr(artifact_store, 'publish')):
        raise ValueError('invalid_export_binding')
    root = Path(scratch_root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('invalid_export_scratch')

    def remaining():
        value = deadline - time.monotonic()
        if not 0 < value <= 3600:
            raise TimeoutError('checkpoint_export_expired')
        return value

    remaining()
    before = _terminal_status(observe_exact, owner, run_id, version, ref)
    if before != 'complete':
        raise ValueError('output_identity_unverified')
    remaining()
    entries = _list_allowed_urls(api, ref, version, {name})
    if name not in entries:
        raise ValueError('artifact_not_available')
    session = None
    if fetch is None:
        import requests
        session = requests.Session()
        session.trust_env = False
        fetch = session.get
    try:
        with tempfile.TemporaryDirectory(prefix='gpu-control-export-', dir=root) as tmp:
            path = Path(tmp) / 'checkpoint.pt'
            try:
                response = fetch(entries[name], stream=True,
                    timeout=(min(5, remaining()), min(30, remaining())), allow_redirects=False,
                    headers={'Accept-Encoding': 'identity'})
            except Exception:
                raise ValueError('checkpoint_export_download_failed') from None
            try:
                length = response.headers.get('Content-Length')
                encoding = response.headers.get('Content-Encoding', 'identity')
                if (response.status_code != 200 or not isinstance(encoding, str) or encoding.lower() != 'identity' or
                        length is not None and (not isinstance(length, str) or not length.isascii() or
                        not length.isdecimal() or int(length) != size)):
                    raise ValueError('checkpoint_export_download_failed')
                digest, received = hashlib.sha256(), 0
                with path.open('xb') as out:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        remaining()
                        if not isinstance(chunk, bytes) or received + len(chunk) > size:
                            raise ValueError('checkpoint_export_download_failed')
                        received += len(chunk)
                        digest.update(chunk)
                        out.write(chunk)
                if received != size or digest.hexdigest() != expected:
                    raise ValueError('checkpoint_export_checksum_mismatch')
            finally:
                response.close()
            if _terminal_status(observe_exact, owner, run_id, version, ref) != before:
                raise ValueError('output_identity_unverified')
            remaining()
            result = artifact_store.publish(path, repo_id=repo_id,
                path_in_repo=f'runs/{run_id}/checkpoint.pt', run_id=run_id, source_sha=source_sha)
            # A timeout or invalid response after publish is ambiguous; the
            # caller must reconcile the exact immutable path, not re-submit.
            remaining()
            if (not isinstance(result, dict) or set(result) != {'service','repo_id','repo_type','path_in_repo',
                    'revision','sha256','size_bytes','run_id','source_sha','private'} or
                    result.get('service') != 'huggingface_hub' or
                    result.get('repo_id') != repo_id or result.get('repo_type') != 'model' or
                    result.get('path_in_repo') != f'runs/{run_id}/checkpoint.pt' or
                    result.get('run_id') != run_id or result.get('source_sha') != source_sha or
                    result.get('private') is not True or result.get('size_bytes') != size or
                    result.get('sha256') != expected or not isinstance(result.get('revision'), str) or
                    re.fullmatch(r'[a-f0-9]{40}', result['revision']) is None):
                raise ValueError('checkpoint_export_receipt_invalid')
            return result
    finally:
        if session is not None:
            session.close()
