import hashlib
import time
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
import requests

from owner_kaggle_upload_entrypoint import main, submit_once, _safe_upload_url
from owner_kaggle_token_guard import DATASET_WRITE_SCOPES


def setup_stage(tmp_path):
    root = tmp_path / 'stage'
    root.mkdir()
    (root / 'source.zip').write_bytes(b'source')
    (root / 'pkg-1-py3-none-any.whl').write_bytes(b'wheel')
    source_hash = hashlib.sha256(b'source').hexdigest()
    wheel_hash = hashlib.sha256(hashlib.sha256(b'wheel').hexdigest().encode()).hexdigest()
    return root, source_hash, wheel_hash


class FakeResponse:
    def __init__(self, status_code=200): self.status_code = status_code
    def close(self): pass


class FakeHttp:
    def __init__(self, calls):
        self._session = requests.Session()
        def send(request, **kwargs):
            calls.append(('api', request.method, request.url, kwargs))
            return FakeResponse()
        self._session.send = send
    def _init_session(self): pass


class FakeClient:
    def __init__(self, calls, blob_url):
        self.http = FakeHttp(calls)
        def start(request):
            self.http._session.send(requests.Request('POST','https://api.kaggle.com/v1/blobs.BlobApiService/StartBlobUpload').prepare())
            calls.append(('blob', request.name))
            return SimpleNamespace(token='opaque-provider-token', create_url=blob_url)
        def create(request):
            self.http._session.send(requests.Request('POST','https://api.kaggle.com/v1/datasets.DatasetApiService/CreateDataset').prepare())
            calls.append(('create', request.owner_slug, request.slug, request.is_private, len(request.files)))
            return SimpleNamespace()
        self.blobs = SimpleNamespace(blob_api_client=SimpleNamespace(start_blob_upload=start))
        self.datasets = SimpleNamespace(dataset_api_client=SimpleNamespace(create_dataset=create))
        def introspect(request):
            self.http._session.send(requests.Request('POST','https://api.kaggle.com/v1/security.OAuthService/IntrospectToken').prepare())
            return SimpleNamespace(active=True, username='owner', exp=int(time.time())+600, scope=' '.join(sorted(DATASET_WRITE_SCOPES)))
        self.security = SimpleNamespace(oauth_client=SimpleNamespace(introspect_token=introspect))
    def __enter__(self): return self
    def __exit__(self, *_): self.http._session.close()
    def http_client(self): return self.http


class FakeUploadSession(requests.Session):
    def __init__(self, calls, status): super().__init__(); self.calls, self.status = calls, status
    def put(self, url, data, **kwargs):
        self.calls.append(('put', url, data.read(), kwargs, self.auth, dict(self.headers), self.trust_env))
        return FakeResponse(self.status)


def test_one_shot_private_upload_never_forwards_token_to_blob(tmp_path):
    root, source, wheel = setup_stage(tmp_path)
    calls = []
    result = submit_once(owner='owner', run_id='a' * 32, source_sha256=source, wheelhouse_sha256=wheel,
        dataset_root=root, token='test-private-token',
        client_factory=lambda _: FakeClient(calls, 'https://storage.googleapis.com/bucket/object?sig=fixture'),
        session_factory=lambda: FakeUploadSession(calls, 200))
    assert result == {'state': 'uncertain'}
    assert len([x for x in calls if x[0] == 'blob']) == 2
    assert {x[1] for x in calls if x[0] == 'blob'} == {'source.gcbundle','pkg-1-py3-none-any.whl'}
    assert len([x for x in calls if x[0] == 'put']) == 2
    assert [x for x in calls if x[0] == 'create'] == [('create','owner','gc-source-' + 'a' * 32,True,2)]
    for call in (x for x in calls if x[0] == 'put'):
        assert call[3]['allow_redirects'] is False and call[4] is None and call[6] is False
        assert 'Authorization' not in call[5] and 'test-private-token' not in repr(call)
    for call in (x for x in calls if x[0] == 'api'):
        assert call[3]['allow_redirects'] is False and call[3]['proxies'] == {} and 'timeout' in call[3]


@pytest.mark.parametrize('allowed', [False, True])
def test_temporary_admin_role_is_used_only_by_opted_in_control_sender(tmp_path, allowed):
    root, source, wheel = setup_stage(tmp_path)
    calls = []
    class AdminClient(FakeClient):
        def __init__(self):
            super().__init__(calls, 'https://storage.googleapis.com/bucket/object?sig=fixture')
            def introspect(_request):
                self.http._session.send(requests.Request('POST',
                    'https://api.kaggle.com/v1/security.OAuthService/IntrospectToken').prepare())
                return SimpleNamespace(active=True, username='owner', exp=int(time.time())+60,
                                       scope='resources.admin:*')
            self.security = SimpleNamespace(oauth_client=SimpleNamespace(introspect_token=introspect))
    arguments=dict(owner='owner', run_id='a'*32, source_sha256=source, wheelhouse_sha256=wheel,
        dataset_root=root, token='child-fixture', client_factory=lambda _: AdminClient(),
        session_factory=lambda: FakeUploadSession(calls, 200), allow_trusted_ephemeral_admin=allowed)
    if allowed:
        assert submit_once(**arguments) == {'state':'uncertain'}
        assert len([x for x in calls if x[0] == 'create']) == 1
        assert all('child-fixture' not in repr(call) for call in calls if call[0] == 'put')
    else:
        with pytest.raises(ValueError, match='kaggle_write_identity_unverified'):
            submit_once(**arguments)
        assert not any(x[0] in {'blob','create','put'} for x in calls)


def test_plan_byte_limit_is_checked_before_any_provider_call(tmp_path):
    root, source, wheel = setup_stage(tmp_path)
    calls = []
    with pytest.raises(ValueError, match='wheelhouse_too_large'):
        submit_once(owner='owner', run_id='a' * 32, source_sha256=source, wheelhouse_sha256=wheel,
            dataset_root=root, token='test-private-token', max_dataset_bytes=10,
            client_factory=lambda _: FakeClient(calls, 'https://storage.googleapis.com/bucket/object?sig=fixture'))
    assert calls == []
    with pytest.raises(ValueError, match='dataset_recovery_limit_exceeded'):
        submit_once(owner='owner', run_id='a' * 32, source_sha256=source, wheelhouse_sha256=wheel,
            dataset_root=root, token='test-private-token', max_dataset_bytes=5)


def test_uploads_source_only_for_provider_runtime_packages(tmp_path):
    root = tmp_path / 'stage'; root.mkdir()
    (root / 'source.zip').write_bytes(b'source')
    calls = []
    result = submit_once(owner='owner', run_id='a' * 32,
        source_sha256=hashlib.sha256(b'source').hexdigest(), wheelhouse_sha256=hashlib.sha256(b'').hexdigest(),
        dataset_root=root, token='test-private-token',
        client_factory=lambda _: FakeClient(calls, 'https://storage.googleapis.com/bucket/object?sig=fixture'),
        session_factory=lambda: FakeUploadSession(calls, 200))
    assert result == {'state': 'uncertain'}
    assert [x for x in calls if x[0] == 'create'] == [('create', 'owner', 'gc-source-' + 'a' * 32, True, 1)]


def test_google_resumable_upload_url_requires_exact_storage_endpoint():
    base='https://www.googleapis.com/upload/storage/v1/b/kaggle-fixture/o'
    assert _safe_upload_url(base+'?uploadType=resumable&upload_id=fixture')
    assert _safe_upload_url('https://storage.googleapis.com/bucket/object?signature=fixture')
    for url in (base,base+'?upload_id=',base+'?upload_id=one&upload_id=two',
                'https://www.googleapis.com/calendar/v3/calendars?upload_id=fixture',
                'https://www.googleapis.com/upload/storage/v1/b/kaggle-fixture/../other/o?upload_id=fixture',
                'https://www.googleapis.com.evil.example/upload/storage/v1/b/kaggle-fixture/o?upload_id=fixture',
                'http://www.googleapis.com/upload/storage/v1/b/kaggle-fixture/o?upload_id=fixture',
                base+'?upload_id=fixture#fragment'):
        assert not _safe_upload_url(url)


@pytest.mark.parametrize('url,status', [('https://other.example/upload', 200), ('https://storage.googleapis.com/b/o', 503)])
def test_bad_target_or_ambiguous_put_never_retries_or_creates(tmp_path, url, status):
    root, source, wheel = setup_stage(tmp_path)
    calls = []
    with pytest.raises(ValueError):
        submit_once(owner='owner', run_id='a' * 32, source_sha256=source, wheelhouse_sha256=wheel,
            dataset_root=root, token='test-private-token', client_factory=lambda _: FakeClient(calls, url),
            session_factory=lambda: FakeUploadSession(calls, status))
    assert len([x for x in calls if x[0] == 'blob']) == 1
    assert len([x for x in calls if x[0] == 'put']) <= 1
    assert not any(x[0] == 'create' for x in calls)


def test_entrypoint_redacts_provider_exception(monkeypatch, capsys):
    monkeypatch.setattr('owner_kaggle_upload_entrypoint.submit_once',
                        lambda **_: (_ for _ in ()).throw(ValueError('secret-signed-url')))
    main()
    output = capsys.readouterr()
    assert output.out.strip() == '{"state":"uncertain"}' and output.err == ''


def test_changed_write_token_never_uploads_or_creates_dataset(tmp_path):
    root, source, wheel = setup_stage(tmp_path)
    calls = []
    client = FakeClient(calls, 'https://storage.googleapis.com/bucket/object?sig=fixture')
    client.security.oauth_client.introspect_token = lambda _: SimpleNamespace(
        active=True, username='another-user', exp=int(time.time())+600, scope=' '.join(sorted(DATASET_WRITE_SCOPES)))
    with pytest.raises(ValueError, match='kaggle_write_identity_unverified'):
        submit_once(owner='owner', run_id='a'*32, source_sha256=source, wheelhouse_sha256=wheel,
                    dataset_root=root, token='test-private-token', client_factory=lambda _:client,
                    session_factory=lambda:FakeUploadSession(calls, 200))
    assert not any(item[0] in {'blob', 'put', 'create'} for item in calls)


def test_real_sdk_serialization_with_mock_http_has_no_retries_or_blob_credentials(tmp_path, monkeypatch):
    import json
    root, source, wheel = setup_stage(tmp_path)
    calls = []
    def fake_send(session, request, **kwargs):
        calls.append((request.method, request.url, dict(request.headers), kwargs))
        response = requests.Response()
        response.status_code = 200
        response._content_consumed = True
        response.request = request
        response.headers['Content-Type'] = 'application/json'
        if request.url.endswith('/IntrospectToken'):
            response._content = json.dumps({'active':True,'username':'owner','exp':int(time.time())+600,
                                            'scope':' '.join(sorted(DATASET_WRITE_SCOPES))}).encode()
        elif request.url.endswith('/StartBlobUpload'):
            response._content = json.dumps({'token': 'opaque', 'createUrl': 'https://storage.googleapis.com/bucket/upload?signature=fixture'}).encode()
        else:
            response._content = b'{}'
        return response
    monkeypatch.setattr(requests.Session, 'send', fake_send)
    assert submit_once(owner='owner', run_id='a' * 32, source_sha256=source, wheelhouse_sha256=wheel,
        dataset_root=root, token='private-test-token') == {'state': 'uncertain'}
    assert len([x for x in calls if x[1].endswith('/StartBlobUpload')]) == 2
    assert len([x for x in calls if x[1].endswith('/CreateDataset')]) == 1
    blob = [x for x in calls if x[0] == 'PUT']
    assert len(blob) == 2 and all('Authorization' not in x[2] for x in blob)
    assert all(x[3]['allow_redirects'] is False for x in calls)
    assert all('timeout' in x[3] for x in calls)
