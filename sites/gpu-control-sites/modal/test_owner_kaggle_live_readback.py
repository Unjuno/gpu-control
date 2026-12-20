from pathlib import Path
from types import SimpleNamespace

import pytest

from owner_kaggle_live_readback import download_exact_dataset, observe_private_kernel, pull_exact_kernel


RUN = 'a' * 32
KERNEL = 'example/gc-run-' + RUN
DATASET = 'example/gc-source-' + RUN


class Api:
    def __init__(self):
        self.calls = []
        self.private = True
        self.version = 1
        self.ref = KERNEL
        self.missing = False

    def build_kaggle_client(self):
        from contextlib import nullcontext
        def get_kernel(request):
            self.calls.append(('get', request.user_name, request.kernel_slug, request.version_label))
            return SimpleNamespace(metadata=None if self.missing else SimpleNamespace(
                ref=self.ref, is_private=self.private, current_version_number=self.version))
        return nullcontext(SimpleNamespace(kernels=SimpleNamespace(kernels_api_client=SimpleNamespace(
            get_kernel=get_kernel))))

    def kernels_status(self, ref):
        self.calls.append(('status', ref))
        return SimpleNamespace(status='running', failure_message='untrusted provider output')

    def dataset_download_files(self, ref, **kwargs):
        self.calls.append(('dataset', ref, kwargs))
        Path(kwargs['path'], 'gc-source-' + RUN + '.zip').write_bytes(b'archive')

    def kernels_pull(self, ref, *, path, metadata, quiet):
        self.calls.append(('pull', ref, path, metadata, quiet))
        assert Path(path).is_file()
        Path(path).write_text('script')
        Path(path).with_name('kernel-metadata.json').write_text('{}')


def test_current_private_kernel_is_bound_to_exact_version():
    api = Api()
    result = observe_private_kernel(api, owner='example', run_id=RUN, version=1)
    assert result['kernel_id'] == KERNEL and result['private'] is True
    assert result['versionNumber'] == 1 and api.calls[-1] == ('status', KERNEL + '/1')
    assert api.calls[0] == ('get', 'example', 'gc-run-' + RUN, 'v1')
    assert 'failureMessage' not in result


@pytest.mark.parametrize('changed', ['public', 'missing', 'wrong_identity', 'version'])
def test_ambiguous_or_nonprivate_kernel_is_rejected(changed):
    api = Api()
    if changed == 'public': api.private = False
    if changed == 'missing': api.missing = True
    if changed == 'wrong_identity': api.ref = 'example/unrelated'
    if changed == 'version': api.version = 2
    with pytest.raises(ValueError, match='kernel_identity_unverified'):
        observe_private_kernel(api, owner='example', run_id=RUN, version=1)
    assert all(call[0] != 'status' for call in api.calls)


def test_dataset_download_uses_exact_version_without_unpacking(tmp_path):
    api = Api()
    path = download_exact_dataset(api, owner='example', run_id=RUN, version=2, destination=tmp_path)
    assert path.read_bytes() == b'archive'
    assert api.calls[0][1] == DATASET + '/2'
    assert api.calls[0][2]['unzip'] is False


def test_kernel_pull_forces_reviewed_runner_filename(tmp_path):
    api = Api()
    root = pull_exact_kernel(api, owner='example', run_id=RUN, version=1, destination=tmp_path)
    assert (root / 'runner.py').read_text() == 'script'
    assert api.calls[0][1] == KERNEL + '/1'
    assert api.calls[0][3:] == (True, True)


def test_download_requires_empty_private_staging_directory(tmp_path):
    (tmp_path / 'extra').write_text('data')
    api = Api()
    with pytest.raises(ValueError, match='invalid_readback_directory'):
        pull_exact_kernel(api, owner='example', run_id=RUN, version=1, destination=tmp_path)
    assert api.calls == []


def test_pinned_sdk_sends_exact_kernel_version_to_provider(monkeypatch, tmp_path):
    # Exercise the real SDK's request construction, with a fake transport: an
    # older SDK silently returned the newest kernel even when a version was
    # provided. No credential or external provider call is involved.
    from contextlib import nullcontext
    from hashlib import sha256
    from importlib import metadata
    import os
    import socket

    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('KAGGLE_CONFIG_DIR', str(tmp_path))
    for name in ('KAGGLE_API_TOKEN', 'KAGGLE_USERNAME', 'KAGGLE_KEY'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(socket, 'create_connection', lambda *args, **kwargs: pytest.fail('unexpected network'))
    monkeypatch.setattr(socket.socket, 'connect', lambda *args, **kwargs: pytest.fail('unexpected network'))
    if os.environ.get('GPU_CONTROL_REQUIRE_KAGGLE_SDK') != '1':
        pytest.importorskip('kaggle')
    assert metadata.version('kaggle') == '2.2.5'
    from kaggle.api.kaggle_api_extended import KaggleApi
    from owner_kaggle_kernel_verify import verify_private_kernel_contents

    requests = []
    metadata = SimpleNamespace(ref=KERNEL, id=1, title='gc-run-' + RUN, language='python',
        kernel_type='script', is_private=True, enable_gpu=True, enable_tpu=False,
        enable_internet=False, category_ids=[], dataset_data_sources=[DATASET],
        kernel_data_sources=[], competition_data_sources=[], model_data_sources=[],
        docker_image='', machine_shape='NvidiaTeslaT4', current_version_number=1)

    def get_kernel(request):
        requests.append(('pull', request.user_name, request.kernel_slug, request.version_label))
        return SimpleNamespace(blob=SimpleNamespace(source='print(1)'), metadata=metadata)

    def get_status(request):
        requests.append(('status', request.user_name, request.kernel_slug, request.version_label))
        return SimpleNamespace(status='running', failure_message='')

    def get_dataset(request):
        requests.append(('dataset', request.owner_slug, request.dataset_slug, request.dataset_version_number))
        return object()

    client = SimpleNamespace(kernels=SimpleNamespace(kernels_api_client=SimpleNamespace(
        get_kernel=get_kernel, get_kernel_session_status=get_status)),
        datasets=SimpleNamespace(dataset_api_client=SimpleNamespace(download_dataset=get_dataset)),
        http_client=lambda: None)
    api = KaggleApi()
    monkeypatch.setattr(api, 'build_kaggle_client', lambda: nullcontext(client))
    monkeypatch.setattr(api, 'download_file', lambda response, outfile, *args: Path(outfile).write_bytes(b'archive'))
    monkeypatch.setattr(api, 'kernels_list_with_response', lambda **_: pytest.fail('listing is not authoritative'))
    result = verify_private_kernel_contents(owner='example', run_id=RUN, version=1,
        accelerator='NvidiaTeslaT4', runner_sha256=sha256(b'print(1)').hexdigest(),
        observe_exact=lambda _: observe_private_kernel(api, owner='example', run_id=RUN, version=1),
        pull_exact=lambda _: pull_exact_kernel(api, owner='example', run_id=RUN, version=1, destination=tmp_path))
    assert result['binding_verified'] is True
    dataset_path = tmp_path / 'dataset'
    dataset_path.mkdir()
    archive = download_exact_dataset(api, owner='example', run_id=RUN, version=2, destination=dataset_path)
    assert archive.read_bytes() == b'archive'
    assert requests == [('pull', 'example', 'gc-run-' + RUN, 'v1'),
                        ('status', 'example', 'gc-run-' + RUN, 'v1'),
                        ('pull', 'example', 'gc-run-' + RUN, 'v1'),
                        ('pull', 'example', 'gc-run-' + RUN, 'v1'),
                        ('status', 'example', 'gc-run-' + RUN, 'v1'),
                        ('dataset', 'example', 'gc-source-' + RUN, 2)]


@pytest.mark.parametrize('source_name',['source.zip','source.gcbundle'])
def test_streamed_dataset_verifies_large_file_without_disk_and_rejects_changed_or_external_url(monkeypatch,source_name):
    import hashlib
    import time
    from contextlib import nullcontext
    from owner_kaggle_live_readback import verify_dataset_streamed
    source = b'source-content'
    wheel = b'w' * (4 * 1024 * 1024)
    source_hash = hashlib.sha256(source).hexdigest()
    wheel_hash = hashlib.sha256(hashlib.sha256(wheel).hexdigest().encode('ascii')).hexdigest()
    files = [SimpleNamespace(name=source_name, url='https://storage.googleapis.com/example/source', total_bytes=len(source)),
             SimpleNamespace(name='example-1-py3-none-any.whl', url='https://storage.googleapis.com/example/wheel', total_bytes=len(wheel))]
    result = SimpleNamespace(dataset_files=files, next_page_token='', error_message='')
    api = SimpleNamespace(build_kaggle_client=lambda: nullcontext(SimpleNamespace(datasets=SimpleNamespace(
        dataset_api_client=SimpleNamespace(list_dataset_files=lambda req: result)))))
    calls = []
    class Response:
        status_code = 200
        def __init__(self, data): self.data, self.headers = data, {'Content-Length': str(len(data))}
        def iter_content(self, chunk_size):
            for index in range(0, len(self.data), chunk_size): yield self.data[index:index + chunk_size]
        def close(self): pass
    def fetch(url, **kwargs):
        calls.append(kwargs)
        return Response(source if url.endswith('/source') else wheel)
    run_id = 'a' * 32
    identity = lambda *_: {'dataset_id': 'example/gc-source-' + run_id, 'private': True, 'status': 'ready', 'version': 1}
    def call():
        return verify_dataset_streamed(api, owner='example', run_id=run_id, version=1,
            source_sha256=source_hash, wheelhouse_sha256=wheel_hash, deadline=time.monotonic() + 10,
            verify_private=identity, fetch=fetch)
    assert call()['wheelhouse_bytes'] == len(wheel)
    assert all(c['allow_redirects'] is False and c['stream'] is True for c in calls)
    # The existing route must fail before any fetch. Only an explicitly
    # bounded future verifier may read the same larger exact dataset.
    import owner_kaggle_live_readback
    monkeypatch.setattr(owner_kaggle_live_readback, 'OWNER_KAGGLE_RECOVERY_MAX_BYTES', len(source) + len(wheel) - 1)
    calls.clear()
    with pytest.raises(ValueError): call()
    assert calls == []
    expanded = verify_dataset_streamed(api, owner='example', run_id=run_id, version=1,
        source_sha256=source_hash, wheelhouse_sha256=wheel_hash, deadline=time.monotonic() + 10,
        verify_private=identity, fetch=fetch, max_total_bytes=len(source) + len(wheel))
    assert expanded['state'] == 'verified' and expanded['wheelhouse_bytes'] == len(wheel)
    for invalid in (True, 0, 5 * 1024**3):
        with pytest.raises(ValueError, match='invalid_dataset_limit'):
            verify_dataset_streamed(api, owner='example', run_id=run_id, version=1,
                source_sha256=source_hash, wheelhouse_sha256=wheel_hash, deadline=time.monotonic() + 10,
                verify_private=identity, fetch=fetch, max_total_bytes=invalid)
    with pytest.raises(ValueError, match='dataset_content_mismatch'):
        verify_dataset_streamed(api, owner='example', run_id=run_id, version=1,
            source_sha256=source_hash, wheelhouse_sha256='0' * 64, deadline=time.monotonic() + 10,
            verify_private=identity, fetch=fetch, max_total_bytes=len(source) + len(wheel))
    monkeypatch.setattr(owner_kaggle_live_readback, 'OWNER_KAGGLE_RECOVERY_MAX_BYTES', 64 * 1024 * 1024)
    # Kaggle's file-list endpoint may leave the URL empty. Resolve each
    # missing URL using the version-bound download endpoint instead.
    files[0].url = ''
    resolved = []
    def resolve(_api, dataset, version, name, _deadline):
        resolved.append((dataset, version, name))
        return 'https://storage.googleapis.com/example/source'
    assert verify_dataset_streamed(api, owner='example', run_id=run_id, version=1,
        source_sha256=source_hash, wheelhouse_sha256=wheel_hash, deadline=time.monotonic() + 10,
        verify_private=identity, fetch=fetch, resolve_url=resolve)['state'] == 'verified'
    assert resolved == [('example/gc-source-' + run_id, 1, source_name)]
    assert all('headers' not in call and 'auth' not in call for call in calls)
    # A declared provider-runtime-only plan can have no downloaded wheels.
    original_files = result.dataset_files
    result.dataset_files = files[:1]
    empty = verify_dataset_streamed(api, owner='example', run_id=run_id, version=1,
        source_sha256=source_hash, wheelhouse_sha256=hashlib.sha256(b'').hexdigest(),
        deadline=time.monotonic() + 10, verify_private=identity, fetch=fetch, resolve_url=resolve)
    assert empty['wheelhouse_bytes'] == 0 and empty['wheelhouse_packages'] == 0
    result.dataset_files = original_files
    files[0].url = 'https://storage.googleapis.com/example/source'
    files[1].url = 'https://example.com/unsafe'
    with pytest.raises(ValueError): call()
    files[1].url = 'https://storage.googleapis.com/example/wheel'
    files[1].total_bytes += 1
    with pytest.raises(ValueError): call()
    files[1].total_bytes = 64 * 1024 * 1024
    calls.clear()
    with pytest.raises(ValueError): call()
    assert calls == []  # Combined transfer cap rejects before download.


def test_dataset_download_url_keeps_auth_on_kaggle_and_rejects_other_redirects(monkeypatch):
    import time
    import requests
    from owner_kaggle_live_readback import _dataset_download_url
    calls = []
    class Response:
        status_code = 302
        headers = {'Location': 'https://storage.googleapis.com/bucket/file?signature=private'}
        def close(self): pass
    response = Response()
    class Session:
        trust_env = True
        def get(self, endpoint, **kwargs):
            calls.append((endpoint, kwargs, self.trust_env))
            return response
        def close(self): pass
    monkeypatch.setattr(requests, 'Session', Session)
    api = SimpleNamespace(config_values={'auth_method': 'ACCESS_TOKEN', 'token': 'private-test-token'})
    url = _dataset_download_url(api, 'example/gc-source-' + 'a' * 32, 1, 'source.zip', time.monotonic() + 10)
    assert url.startswith('https://storage.googleapis.com/')
    endpoint, options, trust_env = calls[0]
    assert endpoint.startswith('https://www.kaggle.com/api/v1/datasets/download/')
    assert options['params'] == {'datasetVersionNumber': 1}
    assert options['headers']['Authorization'] == 'Bearer private-test-token'
    assert options['allow_redirects'] is False and trust_env is False
    response.headers = {'Location': 'https://attacker.invalid/file'}
    with pytest.raises(ValueError, match='dataset_download_url_unavailable'):
        _dataset_download_url(api, 'example/gc-source-' + 'a' * 32, 1, 'source.zip', time.monotonic() + 10)


def test_kernel_http_denial_does_not_disclose_response_or_prove_absence():
    from owner_kaggle_live_readback import KernelReadForbidden
    api = Api()
    def denied():
        exc = RuntimeError('private response')
        exc.response = SimpleNamespace(status_code=403)
        raise exc
    api.build_kaggle_client = denied
    with pytest.raises(KernelReadForbidden, match='^kernel_read_forbidden$'):
        observe_private_kernel(api, owner='example', run_id=RUN, version=1)


@pytest.mark.parametrize('code, wrapped', [(403, True), (403, False), (401, True), (404, False), (500, False)])
def test_kernel_session_denial_uses_http_evidence_only(code, wrapped):
    from owner_kaggle_live_readback import KernelReadForbidden
    from requests import HTTPError
    api = Api()
    def status(ref):
        api.calls.append(('status', ref))
        try:
            raise HTTPError('private provider text 403', response=SimpleNamespace(status_code=code))
        except HTTPError:
            if wrapped:
                raise ValueError('private SDK message 403')
            raise
    api.kernels_status = status
    with pytest.raises(ValueError) as err:
        observe_private_kernel(api, owner='example', run_id=RUN, version=1)
    assert isinstance(err.value, KernelReadForbidden) == (code == 403)
    assert str(err.value) == ('kernel_read_forbidden' if code == 403 else 'kernel_status_unverified')
    assert api.calls == [('get', 'example', 'gc-run-' + RUN, 'v1'), ('status', KERNEL + '/1')]
