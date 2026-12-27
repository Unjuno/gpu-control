"""Fixed, one-attempt Kaggle kernel sender. Not live verified; admission closed.

Only an isolated 60-second Sandbox after a D1-bound one-shot grant may invoke
this worker. Kaggle's existence check and save are not atomic; its output never
claims that a kernel ran, used a GPU, or was cleaned up.
"""
import contextlib
import hashlib
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

from owner_kaggle_live_readback import _DiscardOutput
from owner_kaggle_metadata import make_owner_kaggle_metadata
from owner_kaggle_submit import _read_regular
from owner_kaggle_token_guard import KERNEL_WRITE_SCOPES, require_owner_kaggle_write_token


# Stable diagnostic codes for the fixed sender only. Logs may expire before
# the next status call. Never infer creation, cleanup or retry safety from
# these codes. Legacy exit 0 has no stage information.
SENDER_STAGE_CODES = {
    'validate': 80, 'identity': 81, 'list': 82, 'construct': 83, 'sending': 84,
    'dataset_rejected': 85, 'metadata_rejected': 86, 'provider_error': 87,
    'response_unverified': 88, 'version_reported': 89,
}


def _safe_api_url(url):
    try:
        p = urlsplit(url)
        return (p.scheme == 'https' and p.hostname == 'api.kaggle.com' and p.port in (None, 443) and
                not p.username and not p.password and not p.query and not p.fragment and
                p.path in {'/v1/kernels.KernelsApiService/ListKernels', '/v1/kernels.KernelsApiService/SaveKernel',
                           '/v1/security.OAuthService/IntrospectToken'})
    except (TypeError, ValueError):
        return False


def _save_observation(response, expected_ref):
    """Classify a SaveKernel response without trusting it as execution evidence."""
    if getattr(response, 'invalid_dataset_sources', None):
        return 'dataset_rejected'
    if any(getattr(response, name, None) for name in (
            'invalid_competition_sources', 'invalid_kernel_sources', 'invalid_model_sources', 'invalid_tags')):
        return 'metadata_rejected'
    if getattr(response, 'error', None):
        return 'provider_error'
    version = getattr(response, 'version_number', None)
    if getattr(response, 'ref', None) != expected_ref or type(version) is not int or version != 1:
        return 'response_unverified'
    return 'version_reported'


def _check_inventory(kernels, listing, metadata):
    # Keyword searches can omit private notebooks. Inventory is an extra
    # collision guard only, never a reason to replay an ambiguous save.
    cursors = set()
    for _ in range(5):
        page = kernels.list_kernels(listing)
        items = getattr(page, 'kernels', None)
        if not isinstance(items, list) or len(items) > 100:
            raise ValueError('kernel_absence_unverified')
        for item in items:
            ref, title = getattr(item, 'ref', None), getattr(item, 'title', None)
            if (not isinstance(ref, str) or not ref.strip() or not isinstance(title, str) or
                    not title.strip() or ref.casefold() == metadata['id'].casefold() or
                    title.strip().casefold() == metadata['title'].casefold()):
                raise ValueError('kernel_absence_unverified')
        cursor = getattr(page, 'next_page_token', '')
        if not isinstance(cursor, str) or len(cursor) > 4096 or cursor in cursors:
            raise ValueError('kernel_absence_unverified')
        if not cursor:
            if len(items) == 100:
                raise ValueError('kernel_absence_unverified')
            return
        cursors.add(cursor)
        listing.page_token = cursor
    raise ValueError('kernel_absence_unverified')


_MOUNT = Path('/kernel')
_VOLUME_DIR = Path('/__modal/volumes')


def _open_kernel_mount(stage, volume_id):
    """Pin the read-only, run-specific Volume root supplied by the fixed Sandbox.

    Modal represents a subpath mount by one absolute link to a volume ID.
    Never follow a caller-selected link. Open the expected target directly,
    then read both pinned leaf names relative to that directory descriptor.
    """
    root = Path(stage)
    if volume_id is not None:
        if (root != _MOUNT or not isinstance(volume_id, str) or
                not re.fullmatch(r'vo-[a-zA-Z0-9]{8,128}', volume_id)):
            raise ValueError('invalid_kernel_mount')
        if root.is_symlink():
            expected = _VOLUME_DIR / volume_id
            if os.readlink(root) not in {str(expected), str(expected) + '/'} or expected.resolve(strict=True) != expected:
                raise ValueError('invalid_kernel_mount')
            root = expected
    if root.is_symlink() or not root.is_dir():
        raise ValueError('invalid_kernel_stage')
    return os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)


def push_once(*, owner, run_id, accelerator, runtime_seconds, runner_sha256, dataset_version, stage, token,
              client_factory=None, deadline=None, allow_trusted_ephemeral_admin=False, progress=None, volume_id=None):
    import requests
    from kagglesdk.kaggle_client import KaggleClient
    from kagglesdk.kaggle_env import KaggleEnv
    from kagglesdk.kernels.types.kernels_api_service import ApiListKernelsRequest, ApiSaveKernelRequest, KernelsListViewType
    def record(stage):
        if progress is not None:
            progress['sender_stage'] = stage
    record('validate')
    metadata = make_owner_kaggle_metadata(owner, run_id, accelerator)
    if (type(runtime_seconds) is not int or not 1 <= runtime_seconds <= 3000 or
            type(dataset_version) is not int or dataset_version != 1 or
            not isinstance(token, str) or not 1 <= len(token) <= 8192 or token != token.strip() or
            any(ch.isspace() for ch in token)):
        raise ValueError('invalid_kernel_push')
    root_fd = _open_kernel_mount(stage, volume_id)
    try:
        code = _read_regular('runner.py', 2 * 1024 * 1024, dir_fd=root_fd)
        metadata_bytes = _read_regular('kernel-metadata.json', 8192, dir_fd=root_fd)
    finally:
        os.close(root_fd)
    if hashlib.sha256(code).hexdigest() != runner_sha256 or json.loads(metadata_bytes) != metadata:
        raise ValueError('invalid_kernel_stage')
    text = code.decode('utf-8', errors='strict')
    deadline = time.monotonic() + 50 if deadline is None else deadline
    def remaining():
        seconds = deadline - time.monotonic()
        if not 0 < seconds <= 50:
            raise TimeoutError('kernel_push_timeout')
        return max(0.1, min(10, seconds))
    factory = client_factory or (lambda secret: KaggleClient(env=KaggleEnv.PROD, api_token=secret, verbose=False))
    with factory(token) as client:
        http = client.http_client()
        http._init_session()
        session = http._session
        session.trust_env = False
        session.mount('https://', requests.adapters.HTTPAdapter(max_retries=0))
        original_send = session.send
        save_available = False
        def guarded_send(request, **kwargs):
            nonlocal save_available
            if request.method != 'POST' or not _safe_api_url(request.url):
                raise ValueError('invalid_api_target')
            if request.url.endswith('/SaveKernel'):
                if not save_available:
                    raise ValueError('kernel_save_replay_denied')
                save_available = False
            kwargs.update(timeout=(remaining(), remaining()), allow_redirects=False, proxies={})
            response = original_send(request, **kwargs)
            if not 200 <= response.status_code < 300:
                if progress is not None and response.status_code in (400,401,403,404,409,429):
                    progress['http_status'] = response.status_code
                response.close()
                raise ValueError('kernel_push_failed')
            return response
        session.send = guarded_send
        record('identity')
        require_owner_kaggle_write_token(client, owner, token, required_scopes=KERNEL_WRITE_SCOPES,
            allow_trusted_ephemeral_admin=allow_trusted_ephemeral_admin)
        kernels = client.kernels.kernels_api_client
        listing = ApiListKernelsRequest()
        listing.user, listing.page_size = owner, 100
        listing.group = KernelsListViewType.PROFILE
        record('list')
        _check_inventory(kernels, listing, metadata)
        record('construct')
        request = ApiSaveKernelRequest()
        request.slug, request.new_title, request.text = metadata['id'], metadata['title'], text
        request.language, request.kernel_type = 'python', 'script'
        request.is_private, request.enable_gpu = True, True
        request.enable_tpu, request.enable_internet = False, False
        request.dataset_data_sources = metadata['dataset_sources']
        request.competition_data_sources, request.kernel_data_sources, request.model_data_sources = [], [], []
        request.machine_shape, request.session_timeout_seconds = accelerator, runtime_seconds
        remaining()
        record('sending')
        save_available = True
        response = kernels.save_kernel(request)
        record(_save_observation(response, metadata['id']))
    return {'state': 'uncertain'}


def main():
    progress = {}
    try:
        with contextlib.redirect_stdout(_DiscardOutput()), contextlib.redirect_stderr(_DiscardOutput()):
            push_once(progress=progress, owner=os.environ.get('GPU_CONTROL_KAGGLE_ACCOUNT'), run_id=os.environ.get('GPU_CONTROL_RUN_ID'),
                accelerator=os.environ.get('GPU_CONTROL_ACCELERATOR'), runtime_seconds=int(os.environ.get('GPU_CONTROL_RUNTIME_SECONDS', '0')),
                runner_sha256=os.environ.get('GPU_CONTROL_RUNNER_SHA256'), dataset_version=int(os.environ.get('GPU_CONTROL_DATASET_VERSION', '0')),
                stage='/kernel', token=os.environ.get('KAGGLE_API_TOKEN'),
                volume_id=os.environ.get('GPU_CONTROL_KERNEL_VOLUME_ID', ''),
                allow_trusted_ephemeral_admin=os.environ.get('GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN') == 'true')
    except BaseException:
        pass
    print(json.dumps({'state': 'uncertain', **progress}, separators=(',', ':')))
    return SENDER_STAGE_CODES.get(progress.get('sender_stage'), 90)


if __name__ == '__main__':
    raise SystemExit(main())
