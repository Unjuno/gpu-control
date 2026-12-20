"""Bounded-interface readback using the official Kaggle SDK.

Call only in a credential-isolated trusted worker with a hard process deadline,
memory limit and filesystem quota. These functions perform provider reads; they
do not create, modify or execute a dataset or kernel. Account authorization is
the caller's responsibility. Do not expose SDK exceptions or output to users.
"""
import contextlib
import os
from pathlib import Path

from owner_kaggle_metadata import (OWNER_KAGGLE_RECOVERY_MAX_BYTES, OWNER_KAGGLE_SOURCE_BUNDLE,
    OWNER_KAGGLE_LEGACY_SOURCE_BUNDLE, make_owner_dataset_metadata, make_owner_kaggle_metadata)
from provider_runtime.kaggle_bridge import _status_payload


class _DiscardOutput:
    def write(self, value):
        return len(value)

    def flush(self):
        pass


class KernelReadForbidden(ValueError):
    """A 403 on the exact private kernel cannot establish absence."""


def observe_private_kernel(api, *, owner, run_id, version):
    from kagglesdk.kernels.types.kernels_api_service import ApiGetKernelRequest

    expected = make_owner_kaggle_metadata(owner, run_id, 'NvidiaTeslaT4')['id']
    if type(version) is not int or version != 1:
        raise ValueError('invalid_kernel_version')
    owner_slug, kernel_slug = expected.split('/')
    request = ApiGetKernelRequest()
    request.user_name, request.kernel_slug, request.version_label = owner_slug, kernel_slug, f'v{version}'
    try:
        # Listing with an exact search can omit an existing private kernel.
        # Fetch the exact owner, slug and immutable version directly instead.
        with api.build_kaggle_client() as client:
            response = client.kernels.kernels_api_client.get_kernel(request)
        metadata = getattr(response, 'metadata', None)
    except Exception as exc:
        if getattr(getattr(exc, 'response', None), 'status_code', None) == 403:
            raise KernelReadForbidden('kernel_read_forbidden') from None
        raise ValueError('kernel_identity_unverified') from None
    if (metadata is None or getattr(metadata, 'ref', None) != expected or
            getattr(metadata, 'is_private', None) is not True or
            type(getattr(metadata, 'current_version_number', None)) is not int or
            metadata.current_version_number != version):
        raise ValueError('kernel_identity_unverified')
    try:
        response = api.kernels_status(f'{expected}/{version}')
    except Exception as exc:
        # Kaggle 2.2.5 wraps both 401 and 403 in the same ValueError.
        # Use the original response only, never match provider error text.
        cause = (exc.__cause__ or exc.__context__) if isinstance(exc, ValueError) else None
        if any(getattr(getattr(error, 'response', None), 'status_code', None) == 403
               for error in (exc, cause)):
            raise KernelReadForbidden('kernel_read_forbidden') from None
        raise ValueError('kernel_status_unverified') from None
    status = _status_payload(response, version=version)
    return {'kernel_id': expected, 'private': True, 'versionNumber': status['versionNumber'],
            'status': status['status']}


def download_exact_dataset(api, *, owner, run_id, version, destination):
    dataset = make_owner_dataset_metadata(owner, run_id)['id']
    if type(version) is not int or version < 1:
        raise ValueError('invalid_dataset_version')
    target = Path(destination)
    if target.is_symlink() or not target.is_dir() or any(target.iterdir()):
        raise ValueError('invalid_readback_directory')
    # redirect_stdout is process-wide; run this helper in a dedicated worker.
    with contextlib.redirect_stdout(_DiscardOutput()):
        api.dataset_download_files(f'{dataset}/{version}', path=str(target), force=True, quiet=True, unzip=False)
    archive = target / (dataset.split('/')[1] + '.zip')
    if archive.is_symlink() or not archive.is_file() or set(target.iterdir()) != {archive}:
        raise ValueError('invalid_dataset_download')
    return archive


def pull_exact_kernel(api, *, owner, run_id, version, destination):
    kernel = make_owner_kaggle_metadata(owner, run_id, 'NvidiaTeslaT4')['id']
    if type(version) is not int or version != 1:
        raise ValueError('invalid_kernel_version')
    target = Path(destination)
    if target.is_symlink() or not target.is_dir() or any(target.iterdir()):
        raise ValueError('invalid_readback_directory')
    # The SDK otherwise derives <kernel-slug>.py and rewrites code_file in
    # metadata. An existing file path asks it to use our reviewed runner name.
    path = target / 'runner.py'
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    with contextlib.redirect_stdout(_DiscardOutput()):
        api.kernels_pull(f'{kernel}/{version}', path=str(path), metadata=True, quiet=True)
    if set(target.iterdir()) != {path, target / 'kernel-metadata.json'}:
        raise ValueError('invalid_kernel_download')
    return target


def _dataset_download_url(api, dataset, version, name, deadline):
    """Request a signed file URL without forwarding Kaggle credentials to it."""
    import re
    import time
    from urllib.parse import quote
    import requests
    from owner_kaggle_output_readback import _safe_download_url

    if (not isinstance(dataset, str) or re.fullmatch(r'[A-Za-z0-9_-]+/[A-Za-z0-9_-]+', dataset) is None or
            type(version) is not int or version != 1 or not isinstance(name, str) or
            re.fullmatch(r'[A-Za-z0-9_.+-]{1,255}', name) is None):
        raise ValueError('invalid_dataset_binding')
    config = getattr(api, 'config_values', None)
    token = config.get('token') if isinstance(config, dict) and config.get('auth_method') == 'ACCESS_TOKEN' else None
    if (not isinstance(token, str) or not 1 <= len(token) <= 8192 or
            token != token.strip() or any(ch.isspace() for ch in token)):
        raise ValueError('dataset_credentials_unavailable')
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError('dataset_verification_deadline')
    owner, slug = dataset.split('/')
    endpoint = 'https://www.kaggle.com/api/v1/datasets/download/' + '/'.join(
        quote(part, safe='') for part in (owner, slug, name))
    session = requests.Session()
    session.trust_env = False
    try:
        response = session.get(endpoint, params={'datasetVersionNumber': version},
            headers={'Authorization': 'Bearer ' + token}, timeout=(min(5, seconds), min(5, seconds)),
            allow_redirects=False, stream=True)
        try:
            url = response.headers.get('Location')
            if response.status_code not in (302, 303, 307, 308) or not _safe_download_url(url):
                raise ValueError('dataset_download_url_unavailable')
            return url
        finally:
            response.close()
    except Exception:
        raise ValueError('dataset_download_url_unavailable') from None
    finally:
        session.close()


def verify_dataset_streamed(api, *, owner, run_id, version, source_sha256, wheelhouse_sha256, deadline,
                            verify_private, fetch=None, resolve_url=None, max_total_bytes=None):
    """Verify an exact private dataset without storing wheel bytes locally.

    Each file URL must be a direct allowlisted storage URL. The caller enforces
    a hard wall timeout and isolates credentials; visibility is checked around
    the read. Unsupported provider URL formats fail closed.
    """
    import hashlib
    import re
    import time
    from custom_training_dependencies import MAX_PACKAGES, MAX_WHEELHOUSE_BYTES
    from owner_source_bundle import MAX_ARCHIVE_BYTES
    from owner_kaggle_output_readback import _safe_download_url
    from kagglesdk.datasets.types.dataset_api_service import ApiListDatasetFilesRequest

    # The current live route retains its 64 MiB limit. A future isolated,
    # budget-reserved verifier may explicitly pass a larger immutable bound;
    # its caller must also enforce a hard deadline and account for transfer.
    if max_total_bytes is None:
        max_total_bytes = OWNER_KAGGLE_RECOVERY_MAX_BYTES
    if type(max_total_bytes) is not int or not 1 <= max_total_bytes <= MAX_WHEELHOUSE_BYTES + MAX_ARCHIVE_BYTES:
        raise ValueError('invalid_dataset_limit')

    dataset = make_owner_dataset_metadata(owner, run_id)['id']
    if type(version) is not int or version != 1 or any(
            not isinstance(value, str) or re.fullmatch(r'[a-f0-9]{64}', value) is None
            for value in (source_sha256, wheelhouse_sha256)):
        raise ValueError('invalid_dataset_binding')
    def check_time():
        if time.monotonic() >= deadline:
            raise TimeoutError('dataset_verification_deadline')
    def check_identity():
        result = verify_private(owner, run_id)
        if (not isinstance(result, dict) or result.get('dataset_id') != dataset or
                result.get('private') is not True or result.get('status') != 'ready' or
                type(result.get('version')) is not int or result['version'] != version):
            raise ValueError('dataset_not_verified')
    check_time()
    check_identity()
    entries, seen, token = {}, set(), ''
    try:
        with api.build_kaggle_client() as client:
            for _ in range(10):
                check_time()
                req = ApiListDatasetFilesRequest()
                req.owner_slug, req.dataset_slug = dataset.split('/')
                req.dataset_version_number, req.page_size = version, 100
                if token:
                    req.page_token = token
                result = client.datasets.dataset_api_client.list_dataset_files(req)
                files, next_token = getattr(result, 'dataset_files', None), getattr(result, 'next_page_token', '')
                if (getattr(result, 'error_message', '') or not isinstance(files, list) or len(files) > 100 or
                        not isinstance(next_token, str) or len(next_token) > 2048):
                    raise ValueError('invalid_dataset_listing')
                for item in files:
                    name, url, size = getattr(item, 'name', None), getattr(item, 'url', None), getattr(item, 'total_bytes', None)
                    if (not isinstance(name, str) or name in entries or
                            (name not in {OWNER_KAGGLE_SOURCE_BUNDLE, OWNER_KAGGLE_LEGACY_SOURCE_BUNDLE} and
                             re.fullmatch(r'[A-Za-z0-9_.+-]{1,251}\.whl', name) is None) or
                            not isinstance(url, str) or (url != '' and not _safe_download_url(url)) or
                            type(size) is not int or size < 1 or
                            size > (MAX_ARCHIVE_BYTES if name in {OWNER_KAGGLE_SOURCE_BUNDLE,
                                OWNER_KAGGLE_LEGACY_SOURCE_BUNDLE} else MAX_WHEELHOUSE_BYTES)):
                        raise ValueError('invalid_dataset_listing')
                    entries[name] = (url, size)
                if not next_token:
                    break
                if next_token in seen:
                    raise ValueError('invalid_dataset_listing')
                seen.add(next_token)
                token = next_token
            else:
                raise ValueError('invalid_dataset_listing')
    except Exception:
        raise ValueError('dataset_listing_failed') from None
    source_names = set(entries) & {OWNER_KAGGLE_SOURCE_BUNDLE, OWNER_KAGGLE_LEGACY_SOURCE_BUNDLE}
    if len(source_names) != 1 or not 1 <= len(entries) <= MAX_PACKAGES + 1:
        raise ValueError('invalid_dataset_listing')
    source_name = source_names.pop()
    wheel_bytes = sum(size for name, (_, size) in entries.items() if name != source_name)
    # Bound control-plane transfer independently of the training wheel limit.
    if (not 0 <= wheel_bytes <= MAX_WHEELHOUSE_BYTES or
            wheel_bytes + entries[source_name][1] > max_total_bytes):
        raise ValueError('invalid_dataset_listing')
    session = None
    if fetch is None:
        import requests
        session = requests.Session()
        session.trust_env = False
        fetch = session.get
    hashes = {}
    try:
        for name, (url, expected_size) in entries.items():
            check_time()
            try:
                if not url:
                    url = (resolve_url or _dataset_download_url)(api, dataset, version, name, deadline)
                if not _safe_download_url(url):
                    raise ValueError('dataset_download_failed')
                response = fetch(url, stream=True, timeout=(5, 5), allow_redirects=False)
                try:
                    if response.status_code != 200:
                        raise ValueError('dataset_download_failed')
                    declared = response.headers.get('Content-Length')
                    if declared is not None and (not declared.isascii() or not declared.isdecimal() or int(declared) != expected_size):
                        raise ValueError('dataset_download_failed')
                    digest, read = hashlib.sha256(), 0
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        check_time()
                        if not isinstance(chunk, bytes):
                            raise ValueError('dataset_download_failed')
                        read += len(chunk)
                        if read > expected_size:
                            raise ValueError('dataset_download_failed')
                        digest.update(chunk)
                    if read != expected_size:
                        raise ValueError('dataset_download_failed')
                    hashes[name] = digest.hexdigest()
                finally:
                    response.close()
            except Exception:
                raise ValueError('dataset_download_failed') from None
    finally:
        if session is not None:
            session.close()
    combined = hashlib.sha256('\n'.join(sorted(value for name, value in hashes.items() if name != source_name)).encode('ascii')).hexdigest()
    if hashes[source_name] != source_sha256 or combined != wheelhouse_sha256:
        raise ValueError('dataset_content_mismatch')
    check_time()
    check_identity()
    return {'state': 'verified', 'dataset_id': dataset, 'private': True, 'status': 'ready',
            'version': version, 'binding_verified': True, 'source_sha256': source_sha256,
            'wheelhouse_sha256': combined, 'wheelhouse_bytes': wheel_bytes, 'wheelhouse_packages': len(hashes) - 1}
