"""Fixed one-shot Kaggle dataset worker. Never executes staged source code.

Only run inside the separately isolated 60-second Sandbox after the trusted
control plane has consumed its D1-bound grant. Failure is always uncertain;
this process never retries or claims that a dataset is ready or private.
"""
import contextlib
import json
import os
import re
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

from owner_kaggle_input import copy_mounted_wheelhouse, read_mounted_source_bundle
from owner_kaggle_metadata import OWNER_KAGGLE_RECOVERY_MAX_BYTES, OWNER_KAGGLE_SOURCE_BUNDLE, make_owner_dataset_metadata
from owner_kaggle_output_readback import _safe_download_url
from owner_kaggle_live_readback import _DiscardOutput
from owner_kaggle_token_guard import DATASET_WRITE_SCOPES, require_owner_kaggle_write_token
from custom_training_dependencies import MAX_WHEELHOUSE_BYTES


def _safe_api_url(url):
    try:
        parsed = urlsplit(url)
        return (parsed.scheme == 'https' and parsed.hostname == 'api.kaggle.com' and
            parsed.port in (None, 443) and not parsed.username and not parsed.password and not parsed.query and
            not parsed.fragment and parsed.path in {'/v1/blobs.BlobApiService/StartBlobUpload',
                '/v1/datasets.DatasetApiService/CreateDataset', '/v1/security.OAuthService/IntrospectToken'})
    except (TypeError, ValueError):
        return False


def _safe_upload_url(url):
    """Accept the provider's fixed Google Storage upload endpoints only."""
    if _safe_download_url(url):
        return True
    if not isinstance(url, str) or len(url) > 8192 or any(ch.isspace() for ch in url):
        return False
    try:
        parsed = urlsplit(url)
        query = parse_qs(parsed.query, keep_blank_values=True)
        upload_ids = query.get('upload_id', [])
        return (parsed.scheme == 'https' and parsed.hostname == 'www.googleapis.com' and
            parsed.port in (None, 443) and not parsed.username and not parsed.password and not parsed.fragment and
            re.fullmatch(r'/upload/storage/v1/b/[a-z0-9][a-z0-9._-]{1,221}/o', parsed.path) is not None and
            len(upload_ids) == 1 and bool(upload_ids[0]))
    except (TypeError, ValueError):
        return False


def submit_once(*, owner, run_id, source_sha256, wheelhouse_sha256, dataset_root, token,
                client_factory=None, session_factory=None, deadline=None, max_dataset_bytes=None, runtime_seconds=60,
                allow_trusted_ephemeral_admin=False):
    """Upload verified staged bytes once; any exception means unknown outcome."""
    import requests
    from kagglesdk.blobs.types.blob_api_service import ApiBlobType, ApiStartBlobUploadRequest
    from kagglesdk.datasets.types.dataset_api_service import ApiCreateDatasetRequest, ApiDatasetNewFile
    from kagglesdk.kaggle_client import KaggleClient
    from kagglesdk.kaggle_env import KaggleEnv
    metadata = make_owner_dataset_metadata(owner, run_id)
    if max_dataset_bytes is None:
        max_dataset_bytes = OWNER_KAGGLE_RECOVERY_MAX_BYTES
    if (type(max_dataset_bytes) is not int or not 1 <= max_dataset_bytes <= 4 * 1024**3 + 64 * 1024**2):
        raise ValueError('invalid_dataset_limit')
    if type(runtime_seconds) is not int or runtime_seconds not in (60, 300):
        raise ValueError('invalid_upload_runtime')
    if (not isinstance(token, str) or not 1 <= len(token) <= 8192 or token != token.strip() or
            any(ch.isspace() for ch in token)):
        raise ValueError('invalid_upload_credentials')
    deadline = time.monotonic() + runtime_seconds - 10 if deadline is None else deadline
    def remaining():
        seconds = deadline - time.monotonic()
        if not 0 < seconds <= runtime_seconds - 10:
            raise TimeoutError('upload_timeout')
        return max(0.1, min(10, seconds))
    remaining()
    source = read_mounted_source_bundle(dataset_root, source_sha256)
    if len(source) > max_dataset_bytes:
        raise ValueError('dataset_recovery_limit_exceeded')
    with TemporaryDirectory(prefix='gpu-control-upload-') as temp:
        snapshot = Path(temp) / 'dataset'
        copy_mounted_wheelhouse(dataset_root, wheelhouse_sha256, snapshot, deadline=deadline,
                               max_total_bytes=min(MAX_WHEELHOUSE_BYTES, max_dataset_bytes - len(source)))
        paths = sorted(snapshot.iterdir())
        if len(source) + sum(p.stat().st_size for p in paths) > max_dataset_bytes:
            raise ValueError('dataset_recovery_limit_exceeded')
        source_path = snapshot / OWNER_KAGGLE_SOURCE_BUNDLE
        source_path.write_bytes(source)
        paths.append(source_path)
        factory = client_factory or (lambda secret: KaggleClient(env=KaggleEnv.PROD, api_token=secret, verbose=False))
        with factory(token) as client:
            http = client.http_client()
            http._init_session()
            session = http._session
            session.trust_env = False
            session.mount('https://', requests.adapters.HTTPAdapter(max_retries=0))
            original_send = session.send
            def guarded_send(request, **kwargs):
                if request.method != 'POST' or not _safe_api_url(request.url):
                    raise ValueError('invalid_api_target')
                kwargs.update(timeout=(remaining(), remaining()), allow_redirects=False, proxies={})
                response = original_send(request, **kwargs)
                if not 200 <= response.status_code < 300:
                    response.close()
                    raise ValueError('upload_failed')
                return response
            session.send = guarded_send
            require_owner_kaggle_write_token(client, owner, token, required_scopes=DATASET_WRITE_SCOPES,
                allow_trusted_ephemeral_admin=allow_trusted_ephemeral_admin)
            upload_session = (session_factory or requests.Session)()
            upload_session.trust_env = False
            upload_session.auth = None
            upload_session.headers.pop('Authorization', None)
            upload_session.cookies.clear()
            upload_session.mount('https://', requests.adapters.HTTPAdapter(max_retries=0))
            files = []
            try:
                for path in paths:
                    remaining()
                    request = ApiStartBlobUploadRequest()
                    request.type, request.name = ApiBlobType.DATASET, path.name
                    request.content_length = path.stat().st_size
                    request.last_modified_epoch_seconds = int(path.stat().st_mtime)
                    blob = client.blobs.blob_api_client.start_blob_upload(request)
                    if not isinstance(blob.token, str) or not blob.token or len(blob.token) > 8192 or not _safe_upload_url(blob.create_url):
                        raise ValueError('invalid_blob_response')
                    with path.open('rb') as stream:
                        response = upload_session.put(blob.create_url, data=stream,
                            timeout=(remaining(), remaining()), allow_redirects=False)
                    try:
                        if response.status_code not in (200, 201):
                            raise ValueError('upload_failed')
                    finally:
                        response.close()
                    file = ApiDatasetNewFile()
                    file.token = blob.token
                    files.append(file)
                request = ApiCreateDatasetRequest()
                request.owner_slug, request.slug = metadata['id'].split('/')
                request.title, request.license_name = metadata['title'], metadata['licenses'][0]['name']
                request.is_private, request.files = True, files
                remaining()
                client.datasets.dataset_api_client.create_dataset(request)
            finally:
                upload_session.close()
    return {'state': 'uncertain'}


def main():
    # SDK/provider errors can contain signed URLs or credentials; never emit them.
    try:
        with contextlib.redirect_stdout(_DiscardOutput()), contextlib.redirect_stderr(_DiscardOutput()):
            submit_once(owner=os.environ.get('GPU_CONTROL_KAGGLE_ACCOUNT'), run_id=os.environ.get('GPU_CONTROL_RUN_ID'),
                source_sha256=os.environ.get('GPU_CONTROL_SOURCE_SHA256'), wheelhouse_sha256=os.environ.get('GPU_CONTROL_WHEELHOUSE_SHA256'),
                dataset_root='/dataset', token=os.environ.get('KAGGLE_API_TOKEN'),
                max_dataset_bytes=int(os.environ.get('GPU_CONTROL_DATASET_MAX_BYTES', str(OWNER_KAGGLE_RECOVERY_MAX_BYTES))),
                runtime_seconds=int(os.environ.get('GPU_CONTROL_UPLOAD_RUNTIME_SECONDS', '60')),
                allow_trusted_ephemeral_admin=os.environ.get('GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN') == 'true')
    except BaseException:
        pass
    print(json.dumps({'state': 'uncertain'}, separators=(',', ':')))


if __name__ == '__main__':
    main()
