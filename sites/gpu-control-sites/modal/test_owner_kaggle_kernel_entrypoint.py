import json
import requests
import pytest

from owner_kaggle_kernel_stage import stage_owner_kernel
from owner_kaggle_kernel_entrypoint import main, push_once


def inputs(tmp_path):
    root = tmp_path / 'kernel'
    staged = stage_owner_kernel(root, owner='example', run_id='a' * 32, accelerator='NvidiaTeslaT4',
        source_sha256='1' * 64, manifest_sha256='2' * 64, lock_sha256='3' * 64,
        wheelhouse_sha256='4' * 64, entrypoint='train.py', runtime_seconds=60)
    return dict(owner='example', run_id='a' * 32, accelerator='NvidiaTeslaT4', runtime_seconds=60,
        runner_sha256=staged['runner_sha256'], dataset_version=1, stage=root, token='private-test-token')


def test_real_sdk_kernel_push_is_single_private_bounded_and_no_redirect(tmp_path, monkeypatch):
    calls = []
    def send(session, request, **kwargs):
        calls.append((request, kwargs))
        response = requests.Response(); response.status_code = 200; response.request = request
        response._content_consumed = True; response.headers['Content-Type'] = 'application/json'; response._content = b'{}'
        return response
    monkeypatch.setattr(requests.Session, 'send', send)
    assert push_once(**inputs(tmp_path)) == {'state': 'uncertain'}
    assert len(calls) == 2
    assert calls[0][0].url.endswith('/ListKernels') and calls[1][0].url.endswith('/SaveKernel')
    body = json.loads(calls[1][0].body)
    assert body['isPrivate'] is True and body['enableGpu'] is True and body['enableInternet'] is False
    assert body['sessionTimeoutSeconds'] == 60 and body['slug'] == 'example/gc-run-' + 'a' * 32
    assert all(kwargs['allow_redirects'] is False and kwargs['proxies'] == {} for _, kwargs in calls)


def test_existing_slug_or_http_failure_never_pushes_or_retries(tmp_path, monkeypatch):
    for status, existing in [(200, True), (503, False)]:
        folder = tmp_path / str(status); folder.mkdir()
        calls=[]
        def send(session, request, **_kwargs):
            calls.append(request.url)
            response=requests.Response(); response.status_code=status; response.request=request
            response._content_consumed=True; response.headers['Content-Type']='application/json'
            response._content=json.dumps({'kernels':[{'ref':'example/gc-run-'+'a'*32}]} if existing else {}).encode()
            return response
        monkeypatch.setattr(requests.Session,'send',send)
        with pytest.raises(ValueError): push_once(**inputs(folder))
        assert len(calls)==1 and calls[0].endswith('/ListKernels')


def test_tampered_runner_never_contacts_provider(tmp_path, monkeypatch):
    args=inputs(tmp_path)
    (args['stage'] / 'runner.py').write_text('tampered')
    monkeypatch.setattr(requests.Session,'send',lambda *a,**kw: pytest.fail('must not contact provider'))
    with pytest.raises(ValueError): push_once(**args)


def test_entrypoint_suppresses_secret_and_uncertain_error(monkeypatch, capsys):
    monkeypatch.setattr('owner_kaggle_kernel_entrypoint.push_once', lambda **_: (_ for _ in ()).throw(ValueError('secret')))
    main()
    result=capsys.readouterr()
    assert result.out.strip() == '{"state":"uncertain"}' and result.err == ''
