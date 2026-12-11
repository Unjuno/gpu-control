from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from owner_kaggle_input import collect_owner_outputs
from owner_kaggle_output_readback import read_owner_kaggle_output


RUN = 'a' * 32


class Response:
    def __init__(self, body, status=200):
        self.body = body
        self.status_code = status
        self.headers = {'Content-Length': str(len(body))}

    def iter_content(self, chunk_size):
        yield self.body

    def close(self):
        pass


def test_exact_private_run_is_downloaded_and_independently_verified(tmp_path):
    import json
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'checkpoint.pt').write_bytes(b'checkpoint')
    (source / 'metrics.json').write_text('{"loss":0.5}')
    result = collect_owner_outputs({'state': 'succeeded', 'exit_code': 0, 'output': '',
        'output_truncated': False, 'gpu_activity_seen': False}, source, [])
    result['gpu_usage_evidence'] = 'unverified'
    bodies = {'gpu-control-result.json': json.dumps(result).encode(),
              'checkpoint/checkpoint.pt': b'checkpoint', 'checkpoint/metrics.json': b'{"loss":0.5}'}
    calls = []
    def list_output(request):
        calls.append((request.user_name, request.kernel_slug, request.version_label))
        return SimpleNamespace(next_page_token='', files=[SimpleNamespace(file_name=name,
            url='https://storage.googleapis.com/example/' + name + '?signature=private') for name in bodies])
    client = SimpleNamespace(kernels=SimpleNamespace(kernels_api_client=SimpleNamespace(
        list_kernel_session_output=list_output)))
    api = SimpleNamespace(build_kaggle_client=lambda: nullcontext(client))
    def fetch(url, **kwargs):
        assert kwargs['allow_redirects'] is False
        return Response(bodies[url.split('/example/', 1)[1].split('?', 1)[0]])
    observations = []
    def observe(owner, run_id, version):
        observations.append((owner, run_id, version))
        return {'kernel_id': f'{owner}/gc-run-{run_id}', 'private': True,
                'versionNumber': version, 'status': 'complete'}
    dest = tmp_path / 'download'
    dest.mkdir()
    output = read_owner_kaggle_output(api, owner='example', run_id=RUN, version=1,
        artifact_paths=[], destination=dest, observe_exact=observe, fetch=fetch)
    assert output['state'] == 'completed_gpu_unverified' and output['gpu_used'] is None
    assert calls == [('example', 'gc-run-' + RUN, 'v1')]
    assert observations == [('example', RUN, 1), ('example', RUN, 1)]


@pytest.mark.parametrize('url', ['http://storage.googleapis.com/a', 'https://127.0.0.1/a',
    'https://storage.googleapis.com.evil.example/a', 'https://u:p@storage.googleapis.com/a'])
def test_rejects_nonapproved_download_destinations(tmp_path, url):
    client = SimpleNamespace(kernels=SimpleNamespace(kernels_api_client=SimpleNamespace(
        list_kernel_session_output=lambda _: SimpleNamespace(next_page_token='', files=[
            SimpleNamespace(file_name='gpu-control-result.json', url=url)]))))
    api = SimpleNamespace(build_kaggle_client=lambda: nullcontext(client))
    observe = lambda owner, run_id, version: {'kernel_id': f'{owner}/gc-run-{run_id}',
        'private': True, 'versionNumber': version, 'status': 'complete'}
    with pytest.raises(ValueError):
        read_owner_kaggle_output(api, owner='example', run_id=RUN, version=1,
            artifact_paths=[], destination=tmp_path, observe_exact=observe,
            fetch=lambda *a, **k: pytest.fail('unapproved destination was contacted'))


@pytest.mark.parametrize('problem', ['duplicate', 'pagination_loop', 'oversized', 'redirect', 'public', 'running'])
def test_refuses_ambiguous_or_unsafe_provider_results(tmp_path, problem):
    item = SimpleNamespace(file_name='gpu-control-result.json', url='https://storage.googleapis.com/example/result')
    def listing(_):
        return SimpleNamespace(next_page_token='same' if problem == 'pagination_loop' else '',
                               files=[item, item] if problem == 'duplicate' else [item])
    client = SimpleNamespace(kernels=SimpleNamespace(kernels_api_client=SimpleNamespace(
        list_kernel_session_output=listing)))
    api = SimpleNamespace(build_kaggle_client=lambda: nullcontext(client))
    def observe(owner, run_id, version):
        return {'kernel_id': f'{owner}/gc-run-{run_id}', 'private': problem != 'public',
                'versionNumber': version, 'status': 'running' if problem == 'running' else 'complete'}
    def fetch(*_, **__):
        return Response(b'x' * (65537 if problem == 'oversized' else 1), status=302 if problem == 'redirect' else 200)
    with pytest.raises(ValueError):
        read_owner_kaggle_output(api, owner='example', run_id=RUN, version=1,
            artifact_paths=[], destination=tmp_path, observe_exact=observe, fetch=fetch)


def test_failed_run_without_files_is_reported(tmp_path):
    import json
    body = json.dumps({'state': 'failed', 'exit_code': None, 'failure_code': 'TRAINING_RUNTIME_LIMIT',
        'output': '', 'output_truncated': False, 'gpu_activity_seen': False, 'checkpoint': None,
        'metrics': None, 'artifacts': [], 'gpu_usage_evidence': 'unverified'}).encode()
    client = SimpleNamespace(kernels=SimpleNamespace(kernels_api_client=SimpleNamespace(
        list_kernel_session_output=lambda _: SimpleNamespace(next_page_token='', files=[
            SimpleNamespace(file_name='gpu-control-result.json', url='https://storage.googleapis.com/example/result')]))))
    observe = lambda owner, run_id, version: {'kernel_id': f'{owner}/gc-run-{run_id}',
        'private': True, 'versionNumber': version, 'status': 'error'}
    result = read_owner_kaggle_output(SimpleNamespace(build_kaggle_client=lambda: nullcontext(client)),
        owner='example', run_id=RUN, version=1, artifact_paths=[], destination=tmp_path,
        observe_exact=observe, fetch=lambda *a, **k: Response(body))
    assert result['state'] == 'failed' and result['checkpoint'] is None


def test_signed_url_is_not_in_download_error(tmp_path):
    client = SimpleNamespace(kernels=SimpleNamespace(kernels_api_client=SimpleNamespace(
        list_kernel_session_output=lambda _: SimpleNamespace(next_page_token='', files=[
            SimpleNamespace(file_name='gpu-control-result.json',
                            url='https://storage.googleapis.com/example/result?signature=secret-marker')]))))
    observe = lambda owner, run_id, version: {'kernel_id': f'{owner}/gc-run-{run_id}',
        'private': True, 'versionNumber': version, 'status': 'complete'}
    def fetch(url, **_):
        raise RuntimeError(url)
    with pytest.raises(ValueError) as exc:
        read_owner_kaggle_output(SimpleNamespace(build_kaggle_client=lambda: nullcontext(client)),
            owner='example', run_id=RUN, version=1, artifact_paths=[], destination=tmp_path,
            observe_exact=observe, fetch=fetch)
    assert str(exc.value) == 'output_download_failed'
    assert exc.value.__suppress_context__ is True
