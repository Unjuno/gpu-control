"""Read one terminal private Kaggle kernel's declared output, then verify it.

Only a trusted caller may supply the authenticated SDK, exact owner/run/version,
plan-derived artifact paths, and identity observer. Run in a disposable worker
with a total disk quota, hard wall deadline, and no concurrent untrusted writer.
This code does not submit work or prove owner authorization or cleanup.
"""
import hashlib
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from custom_training_plan import validate_output_paths
from owner_kaggle_metadata import make_owner_kaggle_metadata
from owner_kaggle_output_verify import verify_owner_kaggle_output, parse_owner_kaggle_report, verify_owner_kaggle_report
from custom_training_job import metrics_manifest

_MAX_TOTAL = 1024**3 + 512 * 1024**2 + 65536 + 8192


def read_owner_kaggle_output_streamed(api, *, owner, run_id, version, artifact_paths, destination,
                                      observe_exact, fetch=None, max_total_bytes=_MAX_TOTAL, require_checkpoint=True):
    """Verify output hashes in one pass while keeping only small JSON on disk.

    Caller still enforces a hard wall deadline and resource isolation. Output
    hashes verify bytes read here; they do not establish GPU usage or cleanup.
    """
    ref = make_owner_kaggle_metadata(owner, run_id, 'NvidiaTeslaT4')['id']
    if (type(version) is not int or version != 1 or not isinstance(artifact_paths, list) or
            type(max_total_bytes) is not int or not 1 <= max_total_bytes <= _MAX_TOTAL or
            type(require_checkpoint) is not bool):
        raise ValueError('invalid_output_binding')
    validate_output_paths(['metrics.json', 'checkpoint/checkpoint.pt', *artifact_paths])
    root = Path(destination)
    if root.is_symlink() or not root.is_dir() or any(root.iterdir()):
        raise ValueError('invalid_output_directory')
    allowed = {'gpu-control-result.json': 65536, 'checkpoint/checkpoint.pt': 1024**3,
               'checkpoint/metrics.json': 8192}
    allowed.update({'checkpoint/' + path: 256 * 1024**2 for path in artifact_paths})
    observed_status = _terminal_status(observe_exact, owner, run_id, version, ref)
    entries = _list_allowed_urls(api, ref, version, allowed)
    if 'gpu-control-result.json' not in entries:
        raise ValueError('output_result_missing')
    session = None
    if fetch is None:
        import requests
        session = requests.Session()
        session.trust_env = False
        fetch = session.get
    total = 0

    def consume(name, *, retain=False):
        nonlocal total
        if name not in entries:
            raise ValueError('output_result_missing')
        try:
            response = fetch(entries[name], stream=True, timeout=(5, 30), allow_redirects=False)
        except Exception:
            raise ValueError('output_download_failed') from None
        try:
            if response.status_code != 200:
                raise ValueError('output_download_failed')
            declared = response.headers.get('Content-Length')
            if declared is not None and (not declared.isascii() or not declared.isdecimal() or
                    int(declared) > allowed[name] or total + int(declared) > max_total_bytes):
                raise ValueError('output_size_invalid')
            digest, size, data = hashlib.sha256(), 0, bytearray()
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if not isinstance(chunk, bytes):
                    raise ValueError('output_download_failed')
                size += len(chunk)
                total += len(chunk)
                if size > allowed[name] or total > max_total_bytes:
                    raise ValueError('output_size_invalid')
                digest.update(chunk)
                if retain:
                    data.extend(chunk)
            if size < 1 or declared is not None and size != int(declared):
                raise ValueError('output_size_invalid')
            return size, digest.hexdigest(), bytes(data) if retain else None
        except Exception:
            raise ValueError('output_download_failed') from None
        finally:
            try:
                response.close()
            except Exception:
                pass

    try:
        _, _, raw = consume('gpu-control-result.json', retain=True)
        value = parse_owner_kaggle_report(raw)
        checkpoint = metrics = None
        artifacts = []
        reported_checkpoint = value['checkpoint']
        # Reserve the actual metrics bytes before deciding whether the bounded
        # read can include the checkpoint. Otherwise a checkpoint that barely
        # fits can consume the entire budget and make metrics recovery fail.
        if value['metrics'] is not None:
            _, _, raw_metrics = consume('checkpoint/metrics.json', retain=True)
            with tempfile.TemporaryDirectory(dir=root, prefix='metrics-') as temp:
                (Path(temp) / 'metrics.json').write_bytes(raw_metrics)
                metrics = metrics_manifest(temp)
        if (isinstance(reported_checkpoint, dict) and
                set(reported_checkpoint) == {'filename', 'size_bytes', 'sha256'} and
                reported_checkpoint['filename'] == 'checkpoint.pt' and
                type(reported_checkpoint['size_bytes']) is int and
                1 <= reported_checkpoint['size_bytes'] <= 1024**3 and
                isinstance(reported_checkpoint['sha256'], str) and
                re.fullmatch(r'[a-f0-9]{64}', reported_checkpoint['sha256']) and
                reported_checkpoint['size_bytes'] > max_total_bytes - total):
            # Do not download or assert the checkpoint hash here. Return only
            # independently checked metrics and an explicitly unverified size.
            if (value['state'] != 'succeeded' or value['exit_code'] != 0 or
                    'failure_code' in value or value['metrics'] is None or
                    'checkpoint/checkpoint.pt' not in entries):
                raise ValueError('invalid_output_snapshot')
            if (metrics != value['metrics'] or
                    _terminal_status(observe_exact, owner, run_id, version, ref) != 'complete' or
                    observed_status != 'complete'):
                raise ValueError('output_identity_unverified')
            return {'state':'cleanup_pending', 'provider_state':'complete', 'metrics':metrics,
                    'checkpoint_state':'unverified', 'checkpoint_reported_size_bytes':reported_checkpoint['size_bytes'],
                    'checkpoint_reported_sha256':reported_checkpoint['sha256'],
                    'partial_result_reason':'CHECKPOINT_EXCEEDS_READ_LIMIT', 'gpu_used':None, **({'kaggle_process_sm_observed': True} if value['gpu_activity_seen'] else {})}
        if value['checkpoint'] is not None:
            size, digest, _ = consume('checkpoint/checkpoint.pt')
            checkpoint = {'filename': 'checkpoint.pt', 'size_bytes': size, 'sha256': digest}
        artifact_total = 0
        if value['artifacts']:
            for path in artifact_paths:
                size, digest, _ = consume('checkpoint/' + path)
                artifact_total += size
                if artifact_total > 512 * 1024**2:
                    raise ValueError('artifact_limit_exceeded')
                artifacts.append({'artifact_id': hashlib.sha256(path.encode('utf-8')).hexdigest(),
                                  'path': path, 'size_bytes': size, 'sha256': digest})
        verified = verify_owner_kaggle_report(value, artifact_paths=artifact_paths,
            checkpoint=checkpoint, metrics=metrics, artifacts=artifacts, require_checkpoint=require_checkpoint)
        if (_terminal_status(observe_exact, owner, run_id, version, ref) != observed_status or
                verified['state'] == 'completed_gpu_unverified' and observed_status != 'complete'):
            raise ValueError('output_identity_unverified')
        return verified
    finally:
        if session is not None:
            session.close()


def _safe_download_url(url):
    if not isinstance(url, str) or len(url) > 8192:
        return False
    try:
        parsed = urlsplit(url)
        return (parsed.scheme == 'https' and parsed.hostname == 'storage.googleapis.com' and
                parsed.port in (None, 443) and parsed.username is None and parsed.password is None and
                not parsed.fragment and bool(parsed.path) and not any(ch.isspace() for ch in url))
    except ValueError:
        return False


def _safe_output_url(url):
    """Accept only fixed Kaggle output hosts; never send provider credentials."""
    if _safe_download_url(url):
        return True
    if not isinstance(url, str) or len(url) > 8192:
        return False
    try:
        parsed = urlsplit(url)
        return (parsed.scheme == 'https' and parsed.hostname == 'www.kaggleusercontent.com' and
                parsed.port in (None, 443) and parsed.username is None and parsed.password is None and
                not parsed.fragment and bool(parsed.path) and not any(ch.isspace() for ch in url))
    except ValueError:
        return False


def _terminal_status(observe_exact, owner, run_id, version, ref):
    try:
        value = observe_exact(owner, run_id, version)
    except Exception:
        raise ValueError('output_identity_unverified') from None
    if (not isinstance(value, dict) or value.get('kernel_id') != ref or value.get('private') is not True or
            type(value.get('versionNumber')) is not int or value['versionNumber'] != version or
            not isinstance(value.get('status'), str) or value['status'] not in {'complete', 'error', 'cancelled'}):
        raise ValueError('output_identity_unverified')
    return value['status']


def _list_allowed_urls(api, ref, version, allowed):
    from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest
    entries, seen_tokens, token = {}, set(), ''
    try:
        with api.build_kaggle_client() as client:
            for _ in range(10):
                request = ApiListKernelSessionOutputRequest()
                request.user_name, request.kernel_slug = ref.split('/')
                request.version_label = f'v{version}'
                request.page_size = 100
                if token:
                    request.page_token = token
                response = client.kernels.kernels_api_client.list_kernel_session_output(request)
                files = getattr(response, 'files', None)
                next_token = getattr(response, 'next_page_token', '')
                if (not isinstance(files, list) or len(files) > 100 or not isinstance(next_token, str) or
                        len(next_token) > 2048):
                    raise ValueError('invalid_output_listing')
                for item in files:
                    name = getattr(item, 'file_name', None)
                    if not isinstance(name, str) or len(name) > 512:
                        raise ValueError('invalid_output_listing')
                    if name in allowed:
                        url = getattr(item, 'url', None)
                        if name in entries or not _safe_output_url(url):
                            raise ValueError('invalid_output_listing')
                        entries[name] = url
                if not next_token:
                    return entries
                if next_token in seen_tokens:
                    raise ValueError('invalid_output_listing')
                seen_tokens.add(next_token)
                token = next_token
            raise ValueError('invalid_output_listing')
    except Exception:
        raise ValueError('output_listing_failed') from None


def read_owner_kaggle_output(api, *, owner, run_id, version, artifact_paths, destination,
                             observe_exact, fetch=None):
    # The slug is deterministic and owner/run-bound. Do not take a resource URL
    # from the client, provider log or workload output.
    ref = make_owner_kaggle_metadata(owner, run_id, 'NvidiaTeslaT4')['id']
    if type(version) is not int or version != 1:
        raise ValueError('invalid_output_binding')
    if not isinstance(artifact_paths, list) or any(not isinstance(x, str) for x in artifact_paths):
        raise ValueError('invalid_output_binding')
    validate_output_paths(['metrics.json', 'checkpoint/checkpoint.pt', *artifact_paths])
    root = Path(destination)
    if root.is_symlink() or not root.is_dir() or any(root.iterdir()):
        raise ValueError('invalid_output_directory')
    allowed = {'gpu-control-result.json': 65536, 'checkpoint/checkpoint.pt': 1024**3,
               'checkpoint/metrics.json': 8192}
    allowed.update({'checkpoint/' + path: 256 * 1024**2 for path in artifact_paths})

    observed_status = _terminal_status(observe_exact, owner, run_id, version, ref)
    entries = _list_allowed_urls(api, ref, version, allowed)
    if 'gpu-control-result.json' not in entries:
        raise ValueError('output_result_missing')
    session = None
    if fetch is None:
        import requests
        session = requests.Session()
        session.trust_env = False
        fetch = session.get
    total = 0
    try:
        # Provider output listings omit empty directories. The verifier expects
        # this private directory even when a failed run wrote no artifacts.
        (root / 'checkpoint').mkdir(mode=0o700)
        for name, url in entries.items():
            target = root.joinpath(*name.split('/'))
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                response = fetch(url, stream=True, timeout=(5, 30), allow_redirects=False)
            except Exception:
                raise ValueError('output_download_failed') from None
            try:
                if response.status_code != 200:
                    raise ValueError('output_download_failed')
                declared = response.headers.get('Content-Length')
                if declared is not None and (not declared.isascii() or not declared.isdecimal() or
                        int(declared) > allowed[name]):
                    raise ValueError('output_size_invalid')
                fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                size = 0
                with os.fdopen(fd, 'wb') as stream:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if not isinstance(chunk, bytes):
                            raise ValueError('output_download_failed')
                        size += len(chunk)
                        total += len(chunk)
                        if size > allowed[name] or total > _MAX_TOTAL:
                            raise ValueError('output_size_invalid')
                        stream.write(chunk)
                if size < 1 or declared is not None and size != int(declared):
                    raise ValueError('output_size_invalid')
            except Exception:
                raise ValueError('output_download_failed') from None
            finally:
                try:
                    response.close()
                except Exception:
                    pass
        verified = verify_owner_kaggle_output(root, artifact_paths=artifact_paths)
        if (_terminal_status(observe_exact, owner, run_id, version, ref) != observed_status or
                verified['state'] == 'completed_gpu_unverified' and observed_status != 'complete'):
            raise ValueError('output_identity_unverified')
        return verified
    finally:
        if session is not None:
            session.close()
