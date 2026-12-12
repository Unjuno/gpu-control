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
from owner_kaggle_kernel_verify import verify_private_kernel_contents
from owner_kaggle_metadata import make_owner_dataset_metadata, make_owner_kaggle_metadata
from owner_kaggle_adapter_readback import validate_kaggle_checkpoint_export_request


def export_verified_owner_kaggle_checkpoint(api, *, sites_owner, signed_args, account, artifact_repo,
                                             artifact_store, scratch_root, observe_exact, pull_exact,
                                             deadline, fetch=None):
    """Verify the exact private runner before copying a checkpoint.

    The caller must authenticate the signed Sites request and enforce the
    one-shot claim, budget, hard wall timeout, isolated credentials, and
    bounded private scratch. Destination and account come from trusted config.
    """
    if (not callable(observe_exact) or not callable(pull_exact) or not isinstance(deadline,(int,float)) or
            isinstance(deadline,bool) or not 0 < deadline-time.monotonic() <= 3600):
        raise ValueError('invalid_export_binding')
    options=validate_kaggle_checkpoint_export_request(sites_owner,signed_args,account=account,artifact_repo=artifact_repo)
    owner,run,version=options['owner'],options['run_id'],options['version']
    expected=make_owner_kaggle_metadata(owner,run,options['accelerator'])['id']
    verified=verify_private_kernel_contents(owner=owner,run_id=run,version=version,
        accelerator=options['accelerator'],runner_sha256=options['runner_sha256'],
        observe_exact=observe_exact,pull_exact=pull_exact)
    if (verified.get('state')!='submitted' or verified.get('binding_verified') is not True or
            verified.get('private') is not True or verified.get('kernel_id')!=expected or
            verified.get('version')!=version or verified.get('runner_sha256')!=options['runner_sha256'] or
            verified.get('dataset_id')!=make_owner_dataset_metadata(owner,run)['id'] or deadline<=time.monotonic()):
        raise ValueError('invalid_export_binding')
    def observe(owner_arg,run_arg,version_arg):
        if (owner_arg,run_arg,version_arg)!=(owner,run,version):
            raise ValueError('invalid_export_binding')
        return observe_exact(f'{expected}/{version}')
    return export_owner_kaggle_checkpoint(api,owner=owner,run_id=run,version=version,
        descriptor=options['descriptor'],source_sha=options['source_sha'],artifact_store=artifact_store,
        repo_id=options['artifact_repo'],scratch_root=scratch_root,observe_exact=observe,deadline=deadline,fetch=fetch)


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
                    try:
                        chunks = iter(response.iter_content(chunk_size=1024 * 1024))
                    except Exception:
                        raise ValueError('checkpoint_export_download_failed') from None
                    while True:
                        remaining()
                        try:
                            chunk = next(chunks)
                        except StopIteration:
                            break
                        except Exception:
                            # Streaming failures can contain the signed URL.
                            raise ValueError('checkpoint_export_download_failed') from None
                        if not isinstance(chunk, bytes) or received + len(chunk) > size:
                            raise ValueError('checkpoint_export_download_failed')
                        received += len(chunk)
                        digest.update(chunk)
                        out.write(chunk)
                if received != size or digest.hexdigest() != expected:
                    raise ValueError('checkpoint_export_checksum_mismatch')
            finally:
                try:
                    response.close()
                except Exception:
                    # A cleanup error must not replace the primary result or
                    # expose transport details in a user-facing exception.
                    pass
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
