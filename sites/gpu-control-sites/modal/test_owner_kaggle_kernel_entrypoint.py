import json
import time
import requests
import pytest

from owner_kaggle_kernel_stage import stage_owner_kernel
from owner_kaggle_kernel_entrypoint import main, push_once
from owner_kaggle_token_guard import KERNEL_WRITE_SCOPES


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
        response._content_consumed = True; response.headers['Content-Type'] = 'application/json'
        response._content = (json.dumps({'active':True, 'username':'example', 'exp':int(time.time())+600,
                                        'scope':' '.join(sorted(KERNEL_WRITE_SCOPES))}).encode()
                             if request.url.endswith('/IntrospectToken') else b'{}')
        return response
    monkeypatch.setattr(requests.Session, 'send', send)
    assert push_once(**inputs(tmp_path)) == {'state': 'uncertain'}
    assert len(calls) == 3
    assert calls[0][0].url.endswith('/IntrospectToken') and calls[1][0].url.endswith('/ListKernels') and calls[2][0].url.endswith('/SaveKernel')
    body = json.loads(calls[2][0].body)
    assert body['isPrivate'] is True and body['enableGpu'] is True and body['enableInternet'] is False
    assert body['sessionTimeoutSeconds'] == 60 and body['slug'] == 'example/gc-run-' + 'a' * 32
    assert all(kwargs['allow_redirects'] is False and kwargs['proxies'] == {} for _, kwargs in calls)


@pytest.mark.parametrize('allowed', [False, True])
def test_temporary_admin_role_requires_explicit_isolated_sender_mode(tmp_path, monkeypatch, allowed):
    calls=[]
    def send(session, request, **_kwargs):
        calls.append(request.url)
        response=requests.Response(); response.status_code=200; response.request=request
        response._content_consumed=True; response.headers['Content-Type']='application/json'
        response._content=(json.dumps({'active':True,'username':'example','exp':int(time.time())+60,
                                       'scope':'resources.admin:*'}).encode()
                           if request.url.endswith('/IntrospectToken') else b'{}')
        return response
    monkeypatch.setattr(requests.Session,'send',send)
    if allowed:
        assert push_once(**inputs(tmp_path), allow_trusted_ephemeral_admin=True) == {'state':'uncertain'}
        assert calls[-1].endswith('/SaveKernel')
    else:
        with pytest.raises(ValueError, match='kaggle_write_identity_unverified'):
            push_once(**inputs(tmp_path))
        assert len(calls) == 1 and calls[0].endswith('/IntrospectToken')


def test_existing_slug_or_http_failure_never_pushes_or_retries(tmp_path, monkeypatch):
    for status, existing in [(200, True), (503, False)]:
        folder = tmp_path / str(status); folder.mkdir()
        calls=[]
        def send(session, request, **_kwargs):
            calls.append(request.url)
            response=requests.Response(); response.status_code=200 if request.url.endswith('/IntrospectToken') else status; response.request=request
            response._content_consumed=True; response.headers['Content-Type']='application/json'
            value = ({'active':True,'username':'example','exp':int(time.time())+600,'scope':' '.join(sorted(KERNEL_WRITE_SCOPES))}
                     if request.url.endswith('/IntrospectToken') else {'kernels':[{'ref':'example/gc-run-'+'a'*32}]} if existing else {})
            response._content=json.dumps(value).encode()
            return response
        monkeypatch.setattr(requests.Session,'send',send)
        with pytest.raises(ValueError): push_once(**inputs(folder))
        assert len(calls)==2 and calls[1].endswith('/ListKernels')


def test_tampered_runner_never_contacts_provider(tmp_path, monkeypatch):
    args=inputs(tmp_path)
    (args['stage'] / 'runner.py').write_text('tampered')
    monkeypatch.setattr(requests.Session,'send',lambda *a,**kw: pytest.fail('must not contact provider'))
    with pytest.raises(ValueError): push_once(**args)


@pytest.mark.parametrize('change', [{'active':False}, {'username':'other'}, {'exp':1},
                                    {'scope':' '.join(sorted(KERNEL_WRITE_SCOPES)) + ' admin:*'}])
def test_changed_token_never_lists_or_pushes_a_kernel(tmp_path, monkeypatch, change):
    calls = []
    def send(session, request, **_kwargs):
        calls.append(request.url)
        response = requests.Response(); response.status_code = 200; response.request = request
        response._content_consumed = True; response.headers['Content-Type'] = 'application/json'
        response._content = json.dumps({'active':True,'username':'example','exp':int(time.time())+600,
                                        'scope':' '.join(sorted(KERNEL_WRITE_SCOPES)), **change}).encode()
        return response
    monkeypatch.setattr(requests.Session, 'send', send)
    with pytest.raises(ValueError, match='kaggle_write_identity_unverified'):
        push_once(**inputs(tmp_path))
    assert len(calls) == 1 and calls[0].endswith('/IntrospectToken')


def test_entrypoint_suppresses_secret_and_uncertain_error(monkeypatch, capsys):
    monkeypatch.setattr('owner_kaggle_kernel_entrypoint.push_once', lambda **_: (_ for _ in ()).throw(ValueError('secret')))
    main()
    result=capsys.readouterr()
    assert result.out.strip() == '{"state":"uncertain"}' and result.err == ''


def test_only_bounded_sender_diagnostics_are_returned():
    from types import SimpleNamespace
    from provider_adapter import _kernel_sender_diagnostic
    def read(text):
        return _kernel_sender_diagnostic(SimpleNamespace(stdout=[text]))
    assert read('{"state":"uncertain"}') == {}
    assert read('{"state":"uncertain","sender_stage":"secret"}') == {}
    assert read('{"state":"uncertain","sender_stage":"sending","http_status":403,"data":"secret"}') == {
        'sender_stage':'sending','http_status':403}
    assert read(' '*129+'{"state":"uncertain","sender_stage":"list"}') == {}


@pytest.mark.parametrize('body,expected', [
    ({'invalidDatasetSources':['sensitive'], 'error':'sensitive'}, 'dataset_rejected'),
    ({'invalidTags':['sensitive']}, 'metadata_rejected'),
    ({'error':'sensitive'}, 'provider_error'),
    ({}, 'response_unverified'),
    ({'ref':'example/gc-run-'+'a'*32,'versionNumber':2}, 'response_unverified'),
    ({'ref':'other/gc-run-'+'a'*32,'versionNumber':1}, 'response_unverified'),
    ({'ref':'example/gc-run-'+'a'*32,'versionNumber':1}, 'version_reported'),
])
def test_save_body_never_authorizes_replay_or_completion(tmp_path, monkeypatch, body, expected):
    calls = []
    def send(session, request, **kwargs):
        action = request.url.split('/')[-1]
        calls.append(action)
        response = requests.Response()
        response.status_code = 200
        response.request = request
        response._content_consumed = True
        response.headers['Content-Type'] = 'application/json'
        response._content = json.dumps({'IntrospectToken':{'active':True,'username':'example',
            'exp':int(time.time())+600,'scope':' '.join(sorted(KERNEL_WRITE_SCOPES))},
            'SaveKernel':body,'ListKernels':{}}[action]).encode()
        return response
    monkeypatch.setattr(requests.Session,'send',send)
    progress = {}
    assert push_once(**inputs(tmp_path),progress=progress) == {'state':'uncertain'}
    assert progress == {'sender_stage':expected}
    assert calls == ['IntrospectToken','ListKernels','SaveKernel']


@pytest.mark.parametrize('case', ['ref', 'title', 'repeat', 'missing', 'truncated', 'clean', 'retry'])
def test_unfiltered_owner_inventory_and_save_guard(tmp_path, monkeypatch, case):
    actions = []
    def send(session, request, **kwargs):
        action = request.url.split('/')[-1]
        actions.append(action)
        if action == 'IntrospectToken':
            value = {'active': True, 'username': 'example', 'exp': int(time.time())+600,
                     'scope': ' '.join(sorted(KERNEL_WRITE_SCOPES))}
        elif action == 'ListKernels':
            body = json.loads(request.body)
            assert not body.get('search') and body['user'] == 'example'
            if len(actions) == 2:
                value = {'nextPageToken':'second','kernels':[{'ref':'example/first','title':'First'}]}
            else:
                assert body['pageToken'] == 'second'
                item = {'ref':'example/other','title':'Other'}
                if case == 'ref':
                    item['ref'] = 'Example/gc-run-'+'a'*32
                if case == 'title':
                    item['title'] = 'GC-RUN-'+'a'*32
                if case == 'missing':
                    del item['ref']
                value = {'kernels':[item]*(100 if case == 'truncated' else 1)}
                if case == 'repeat':
                    value['nextPageToken'] = 'second'
        else:
            assert action == 'SaveKernel'
            if case == 'retry':
                with pytest.raises(ValueError, match='kernel_save_replay_denied'):
                    session.send(request)
            value = {}
        response = requests.Response()
        response.status_code, response.request, response._content_consumed = 200, request, True
        response.headers['Content-Type'] = 'application/json'
        response._content = json.dumps(value).encode()
        return response
    monkeypatch.setattr(requests.Session, 'send', send)
    if case in ('clean', 'retry'):
        push_once(**inputs(tmp_path))
        assert actions.count('SaveKernel') == 1
    else:
        with pytest.raises(ValueError, match='kernel_absence_unverified'):
            push_once(**inputs(tmp_path))
        assert 'SaveKernel' not in actions
    assert actions.count('ListKernels') == 2


@pytest.mark.parametrize('stage,code',[
    ('validate',80),('identity',81),('list',82),('construct',83),('sending',84),
    ('dataset_rejected',85),('metadata_rejected',86),('provider_error',87),
    ('response_unverified',88),('version_reported',89)])
def test_sender_stage_survives_expired_logs(monkeypatch, capsys, stage, code):
    from provider_adapter import _kernel_sender_diagnostic
    class Expired:
        @property
        def stdout(self):
            raise LookupError('private detail')
    def simulate(progress, **_):
        progress['sender_stage']=stage
        raise RuntimeError('private detail')
    monkeypatch.setattr('owner_kaggle_kernel_entrypoint.push_once',simulate)
    assert main()==code
    assert json.loads(capsys.readouterr().out)=={'state':'uncertain','sender_stage':stage}
    assert _kernel_sender_diagnostic(Expired(),code)=={'sender_stage':stage}
    for unknown in (0,1,90,137,-9,None,True):
        assert _kernel_sender_diagnostic(Expired(),unknown)=={}


def test_conflicting_sender_stage_is_inconclusive():
    from types import SimpleNamespace
    from provider_adapter import _kernel_sender_diagnostic
    sandbox=SimpleNamespace(stdout=['{"state":"uncertain","sender_stage":"sending","http_status":403}'])
    assert _kernel_sender_diagnostic(sandbox,89)=={}
    assert _kernel_sender_diagnostic(sandbox,84)=={'sender_stage':'sending','http_status':403}


@pytest.mark.parametrize('variant', ['exact', 'mismatch', 'unbound', 'wrong_root', 'traversal',
                                     'second_link', 'runner_link', 'metadata_link', 'noncanonical'])
def test_modal_mount_is_bound_to_exact_volume_and_files(tmp_path, monkeypatch, variant):
    import owner_kaggle_kernel_entrypoint as sender
    base=tmp_path.resolve()
    args=inputs(base)
    directory=base/'volumes'
    directory.mkdir()
    volume_id='vo-0123456789abcdef'
    root=directory/volume_id
    args['stage'].rename(root)
    mount=base/'kernel'
    monkeypatch.setattr(sender,'_MOUNT',mount)
    monkeypatch.setattr(sender,'_VOLUME_DIR',directory)
    if variant=='second_link':
        root.rename(directory/'other')
        root.symlink_to(directory/'other')
    if variant in ('runner_link','metadata_link'):
        leaf=root/('runner.py' if variant=='runner_link' else 'kernel-metadata.json')
        leaf.rename(base/'outside')
        leaf.symlink_to(base/'outside')
    mount.symlink_to(directory/'..'/'volumes'/volume_id if variant=='noncanonical' else root)
    if variant=='wrong_root':
        mount=base/'different'
        mount.symlink_to(root)
    args['stage']=mount
    args['volume_id']={'mismatch':'vo-1234567890','traversal':'../volumes/'+volume_id,
                       'unbound':None}.get(variant,volume_id)
    calls=[]
    def stop(_):
        calls.append('client')
        raise RuntimeError('no network')
    if variant=='exact':
        with pytest.raises(RuntimeError, match='no network'):
            push_once(**args,client_factory=stop)
        assert calls==['client']
    else:
        with pytest.raises((ValueError,OSError)):
            push_once(**args,client_factory=stop)
        assert not calls
