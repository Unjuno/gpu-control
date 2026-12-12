from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from owner_kaggle_input import collect_owner_outputs
from owner_kaggle_output_readback import read_owner_kaggle_output, read_owner_kaggle_output_streamed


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


@pytest.mark.parametrize('reader', [read_owner_kaggle_output, read_owner_kaggle_output_streamed])
def test_exact_private_run_is_downloaded_and_independently_verified(tmp_path, reader):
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
    output = reader(api, owner='example', run_id=RUN, version=1,
        artifact_paths=[], destination=dest, observe_exact=observe, fetch=fetch)
    assert output['state'] == 'completed_gpu_unverified' and output['gpu_used'] is None
    assert calls == [('example', 'gc-run-' + RUN, 'v1')]
    assert observations == [('example', RUN, 1), ('example', RUN, 1)]
    if reader is read_owner_kaggle_output_streamed:
        assert list(dest.iterdir()) == [], 'checkpoint bytes must not be stored on scratch disk'


def test_streamed_output_rejects_changed_checkpoint_bytes(tmp_path):
    import json
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'checkpoint.pt').write_bytes(b'checkpoint')
    (source / 'metrics.json').write_text('{"loss":0.5}')
    result = collect_owner_outputs({'state': 'succeeded', 'exit_code': 0, 'output': '',
        'output_truncated': False, 'gpu_activity_seen': False}, source, [])
    result['gpu_usage_evidence'] = 'unverified'
    bodies = {'gpu-control-result.json': json.dumps(result).encode(),
              'checkpoint/checkpoint.pt': b'corrupted!', 'checkpoint/metrics.json': b'{"loss":0.5}'}
    client = SimpleNamespace(kernels=SimpleNamespace(kernels_api_client=SimpleNamespace(
        list_kernel_session_output=lambda _: SimpleNamespace(next_page_token='', files=[
            SimpleNamespace(file_name=name, url='https://storage.googleapis.com/example/' + name) for name in bodies]))))
    api = SimpleNamespace(build_kaggle_client=lambda: nullcontext(client))
    observe = lambda owner, run_id, version: {'kernel_id': f'{owner}/gc-run-{run_id}',
        'private': True, 'versionNumber': version, 'status': 'complete'}
    dest = tmp_path / 'out'
    dest.mkdir()
    with pytest.raises(ValueError, match='output_digest_mismatch'):
        read_owner_kaggle_output_streamed(api, owner='example', run_id=RUN, version=1,
            artifact_paths=[], destination=dest, observe_exact=observe,
            fetch=lambda url, **_: Response(bodies[url.split('/example/', 1)[1]]))
    assert list(dest.iterdir()) == []


def test_streamed_evaluation_accepts_metrics_without_checkpoint_only_when_bound(tmp_path):
    import json
    source = tmp_path / 'source'; source.mkdir()
    (source / 'metrics.json').write_text('{"score":0.5}')
    report = collect_owner_outputs({'state':'succeeded','exit_code':0,'output':'','output_truncated':False,
        'gpu_activity_seen':False}, source, [], require_checkpoint=False)
    report['gpu_usage_evidence'] = 'unverified'
    bodies = {'gpu-control-result.json':json.dumps(report).encode(), 'checkpoint/metrics.json':b'{"score":0.5}'}
    client = SimpleNamespace(kernels=SimpleNamespace(kernels_api_client=SimpleNamespace(
        list_kernel_session_output=lambda _:SimpleNamespace(next_page_token='',files=[
            SimpleNamespace(file_name=name,url='https://storage.googleapis.com/example/'+name) for name in bodies]))))
    api = SimpleNamespace(build_kaggle_client=lambda:nullcontext(client))
    observe = lambda owner, run_id, version:{'kernel_id':f'{owner}/gc-run-{run_id}',
        'private':True,'versionNumber':version,'status':'complete'}
    fetch = lambda url, **_:Response(bodies[url.split('/example/',1)[1]])
    dest = tmp_path / 'out'; dest.mkdir()
    result=read_owner_kaggle_output_streamed(api,owner='example',run_id=RUN,version=1,artifact_paths=[],
        destination=dest,observe_exact=observe,fetch=fetch,require_checkpoint=False)
    assert result['state']=='completed_gpu_unverified' and result['checkpoint'] is None
    assert result['gpu_used'] is None and result['metrics']['values']['score']==0.5
    with pytest.raises(ValueError):
        read_owner_kaggle_output_streamed(api,owner='example',run_id=RUN,version=1,artifact_paths=[],
            destination=dest,observe_exact=observe,fetch=fetch)


def test_streamed_output_returns_verified_metrics_without_downloading_large_checkpoint(tmp_path):
    import json
    source = tmp_path / 'source'; source.mkdir()
    (source / 'checkpoint.pt').write_bytes(b'x' * 2048)
    (source / 'metrics.json').write_text('{"loss":0.5}')
    report = collect_owner_outputs({'state':'succeeded','exit_code':0,'output':'','output_truncated':False,
        'gpu_activity_seen':False}, source, [])
    report['gpu_usage_evidence'] = 'unverified'
    bodies = {'gpu-control-result.json': json.dumps(report).encode(), 'checkpoint/checkpoint.pt': b'x' * 2048,
              'checkpoint/metrics.json': b'{"loss":0.5}'}
    client = SimpleNamespace(kernels=SimpleNamespace(kernels_api_client=SimpleNamespace(
        list_kernel_session_output=lambda _: SimpleNamespace(next_page_token='', files=[
            SimpleNamespace(file_name=name, url='https://storage.googleapis.com/example/' + name) for name in bodies]))))
    consumed = []
    class ObservedResponse(Response):
        def iter_content(self, chunk_size):
            consumed.append(len(self.body)); yield self.body
    dest = tmp_path / 'out'; dest.mkdir()
    result = read_owner_kaggle_output_streamed(SimpleNamespace(build_kaggle_client=lambda: nullcontext(client)),
        owner='example', run_id=RUN, version=1, artifact_paths=[], destination=dest, max_total_bytes=1024,
        observe_exact=lambda owner, run_id, version: {'kernel_id': f'{owner}/gc-run-{run_id}',
            'private':True,'versionNumber':version,'status':'complete'},
        fetch=lambda url, **_: ObservedResponse(bodies[url.split('/example/', 1)[1]]))
    assert consumed == [len(bodies['gpu-control-result.json']), len(bodies['checkpoint/metrics.json'])]
    assert result['state'] == 'cleanup_pending' and result['checkpoint_state'] == 'unverified'
    assert result['metrics']['values']['loss'] == 0.5 and result['gpu_used'] is None
    assert result['checkpoint_reported_size_bytes'] == 2048 and 'checkpoint' not in result
    assert result['checkpoint_reported_sha256'] == report['checkpoint']['sha256']
    bodies['checkpoint/metrics.json'] = b'{"loss":0.9}'
    with pytest.raises(ValueError, match='output_identity_unverified'):
        read_owner_kaggle_output_streamed(SimpleNamespace(build_kaggle_client=lambda:nullcontext(client)),
            owner='example',run_id=RUN,version=1,artifact_paths=[],destination=dest,max_total_bytes=1024,
            observe_exact=lambda owner,run_id,version:{'kernel_id':f'{owner}/gc-run-{run_id}',
                'private':True,'versionNumber':version,'status':'complete'},
            fetch=lambda url,**_:Response(bodies[url.split('/example/',1)[1]]))


def test_checkpoint_that_fits_only_without_metrics_returns_partial_result(tmp_path):
    import json
    source = tmp_path / 'source'; source.mkdir()
    (source / 'checkpoint.pt').write_bytes(b'x' * 256)
    (source / 'metrics.json').write_text('{"loss":0.5}')
    report = collect_owner_outputs({'state':'succeeded','exit_code':0,'output':'',
        'output_truncated':False,'gpu_activity_seen':False}, source, [])
    report['gpu_usage_evidence'] = 'unverified'
    bodies = {'gpu-control-result.json':json.dumps(report).encode(),
        'checkpoint/checkpoint.pt':b'x' * 256,'checkpoint/metrics.json':b'{"loss":0.5}'}
    client = SimpleNamespace(kernels=SimpleNamespace(kernels_api_client=SimpleNamespace(
        list_kernel_session_output=lambda _:SimpleNamespace(next_page_token='',files=[
            SimpleNamespace(file_name=name,url='https://storage.googleapis.com/example/'+name) for name in bodies]))))
    calls = []
    def fetch(url, **_):
        name = url.split('/example/',1)[1]; calls.append(name)
        return Response(bodies[name])
    dest = tmp_path / 'out'; dest.mkdir()
    result = read_owner_kaggle_output_streamed(SimpleNamespace(build_kaggle_client=lambda:nullcontext(client)),
        owner='example',run_id=RUN,version=1,artifact_paths=[],destination=dest,
        max_total_bytes=len(bodies['gpu-control-result.json']) + 256,
        observe_exact=lambda owner,run_id,version:{'kernel_id':f'{owner}/gc-run-{run_id}',
            'private':True,'versionNumber':version,'status':'complete'},fetch=fetch)
    assert calls == ['gpu-control-result.json','checkpoint/metrics.json']
    assert result['state'] == 'cleanup_pending' and result['checkpoint_state'] == 'unverified'
    assert result['metrics']['values']['loss'] == 0.5
    assert result['checkpoint_reported_sha256'] == report['checkpoint']['sha256']


def test_streamed_output_hashes_checkpoint_and_artifact_without_disk_copies(tmp_path):
    import json
    source = tmp_path / 'source'
    (source / 'artifacts').mkdir(parents=True)
    checkpoint = b'x' * (2 * 1024 * 1024 + 3)
    artifact = b'y' * (1024 * 1024 + 11)
    (source / 'checkpoint.pt').write_bytes(checkpoint)
    (source / 'metrics.json').write_text('{"loss":0.5}')
    (source / 'artifacts' / 'report.bin').write_bytes(artifact)
    result = collect_owner_outputs({'state': 'succeeded', 'exit_code': 0, 'output': '',
        'output_truncated': False, 'gpu_activity_seen': False}, source, ['artifacts/report.bin'])
    result['gpu_usage_evidence'] = 'unverified'
    bodies = {'gpu-control-result.json': json.dumps(result).encode(), 'checkpoint/checkpoint.pt': checkpoint,
              'checkpoint/metrics.json': b'{"loss":0.5}', 'checkpoint/artifacts/report.bin': artifact}
    client = SimpleNamespace(kernels=SimpleNamespace(kernels_api_client=SimpleNamespace(
        list_kernel_session_output=lambda _: SimpleNamespace(next_page_token='', files=[
            SimpleNamespace(file_name=name, url='https://storage.googleapis.com/example/' + name) for name in bodies]))))
    class StreamResponse(Response):
        def iter_content(self, chunk_size):
            assert chunk_size == 1024 * 1024
            for start in range(0, len(self.body), chunk_size):
                yield self.body[start:start + chunk_size]
    observe = lambda owner, run_id, version: {'kernel_id': f'{owner}/gc-run-{run_id}',
        'private': True, 'versionNumber': version, 'status': 'complete'}
    dest = tmp_path / 'out'
    dest.mkdir()
    output = read_owner_kaggle_output_streamed(SimpleNamespace(build_kaggle_client=lambda: nullcontext(client)),
        owner='example', run_id=RUN, version=1, artifact_paths=['artifacts/report.bin'], destination=dest,
        observe_exact=observe, fetch=lambda url, **_: StreamResponse(bodies[url.split('/example/', 1)[1]]))
    assert output['checkpoint'] == result['checkpoint']
    assert output['artifacts'] == result['artifacts']
    assert output['gpu_used'] is None and list(dest.iterdir()) == []


@pytest.mark.parametrize('url', ['http://storage.googleapis.com/a', 'https://127.0.0.1/a',
    'https://storage.googleapis.com.evil.example/a', 'https://u:p@storage.googleapis.com/a',
    'http://www.kaggleusercontent.com/a', 'https://www.kaggleusercontent.com.evil.example/a',
    'https://other.kaggleusercontent.com/a', 'https://u:p@www.kaggleusercontent.com/a',
    'https://www.kaggleusercontent.com/a#fragment'])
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


@pytest.mark.parametrize('reader', [read_owner_kaggle_output, read_owner_kaggle_output_streamed])
@pytest.mark.parametrize('problem', ['duplicate', 'pagination_loop', 'oversized', 'redirect', 'public', 'running'])
def test_refuses_ambiguous_or_unsafe_provider_results(tmp_path, problem, reader):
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
        reader(api, owner='example', run_id=RUN, version=1,
            artifact_paths=[], destination=tmp_path, observe_exact=observe, fetch=fetch)


@pytest.mark.parametrize('host', ['storage.googleapis.com', 'www.kaggleusercontent.com'])
@pytest.mark.parametrize('reader', [read_owner_kaggle_output, read_owner_kaggle_output_streamed])
def test_failed_run_without_files_is_reported(tmp_path, host, reader):
    import json
    body = json.dumps({'state': 'failed', 'exit_code': None, 'failure_code': 'TRAINING_RUNTIME_LIMIT',
        'output': '', 'output_truncated': False, 'gpu_activity_seen': False, 'checkpoint': None,
        'metrics': None, 'artifacts': [], 'gpu_usage_evidence': 'unverified'}).encode()
    client = SimpleNamespace(kernels=SimpleNamespace(kernels_api_client=SimpleNamespace(
        list_kernel_session_output=lambda _: SimpleNamespace(next_page_token='', files=[
            SimpleNamespace(file_name='gpu-control-result.json', url=f'https://{host}/example/result?signature=private')]))))
    observe = lambda owner, run_id, version: {'kernel_id': f'{owner}/gc-run-{run_id}',
        'private': True, 'versionNumber': version, 'status': 'error'}
    def fetch(url, **kwargs):
        assert url.startswith(f'https://{host}/')
        assert kwargs['allow_redirects'] is False and 'headers' not in kwargs
        return Response(body)
    result = reader(SimpleNamespace(build_kaggle_client=lambda: nullcontext(client)),
        owner='example', run_id=RUN, version=1, artifact_paths=[], destination=tmp_path,
        observe_exact=observe, fetch=fetch)
    assert result['state'] == 'failed' and result['checkpoint'] is None


def test_output_host_does_not_expand_dataset_or_upload_destinations():
    from owner_kaggle_output_readback import _safe_download_url, _safe_output_url
    from owner_kaggle_upload_entrypoint import _safe_upload_url
    url = 'https://www.kaggleusercontent.com/private/result?signature=fixture'
    assert _safe_output_url(url)
    assert not _safe_download_url(url) and not _safe_upload_url(url)


@pytest.mark.parametrize('reader', [read_owner_kaggle_output, read_owner_kaggle_output_streamed])
def test_signed_url_is_not_in_download_error(tmp_path, reader):
    client = SimpleNamespace(kernels=SimpleNamespace(kernels_api_client=SimpleNamespace(
        list_kernel_session_output=lambda _: SimpleNamespace(next_page_token='', files=[
            SimpleNamespace(file_name='gpu-control-result.json',
                            url='https://storage.googleapis.com/example/result?signature=secret-marker')]))))
    observe = lambda owner, run_id, version: {'kernel_id': f'{owner}/gc-run-{run_id}',
        'private': True, 'versionNumber': version, 'status': 'complete'}
    def fetch(url, **_):
        raise RuntimeError(url)
    with pytest.raises(ValueError) as exc:
        reader(SimpleNamespace(build_kaggle_client=lambda: nullcontext(client)),
            owner='example', run_id=RUN, version=1, artifact_paths=[], destination=tmp_path,
            observe_exact=observe, fetch=fetch)
    assert str(exc.value) == 'output_download_failed'
    assert exc.value.__suppress_context__ is True
