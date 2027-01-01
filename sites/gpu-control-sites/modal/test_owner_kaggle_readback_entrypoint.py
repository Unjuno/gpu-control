import json
import sys
from types import SimpleNamespace

import pytest

from owner_kaggle_readback_entrypoint import main, run_readback


ARGS = ['kernel', '--owner', 'example', '--run-id', 'a' * 32, '--version', '1',
        '--runner-sha256', 'b' * 64, '--accelerator', 'NvidiaTeslaT4']


def test_read_only_token_rejects_write_scope_and_wrong_identity():
    import time
    from owner_kaggle_readback_entrypoint import _read_only_personal_scopes
    response = SimpleNamespace(active=True, username='example', exp=int(time.time()) + 600,
                               scope='datasets.get:* kernels.get:*')
    client = SimpleNamespace(security=SimpleNamespace(oauth_client=SimpleNamespace(introspect_token=lambda _: response)))
    class Context:
        def __enter__(self): return client
        def __exit__(self, *_): pass
    api = SimpleNamespace(_authenticated=True,
        config_values={'auth_method': 'ACCESS_TOKEN', 'username': 'example', 'token': 'secret'},
        build_kaggle_client=Context)
    assert _read_only_personal_scopes(api, 'example') is True
    # A live provider check showed that a short-lived resources.admin:<id>
    # token could still read a different private dataset. Never infer a safe
    # per-resource boundary from that scope's spelling alone.
    for scope in ('datasets.get:* kernels.get:* kernels.execute:*', 'resources.admin:*',
                  'resources.admin:12345', 'datasets.get:*'):
        response.scope = scope
        assert _read_only_personal_scopes(api, 'example') is False
    response.scope = 'datasets.get:* kernels.get:*'
    response.username = 'someone-else'
    assert _read_only_personal_scopes(api, 'example') is False


def test_readback_accepts_broad_temporary_token_only_when_worker_is_opted_in(monkeypatch):
    import time
    from owner_kaggle_readback_entrypoint import _authorized_readback_token, _read_only_personal_scopes
    response=SimpleNamespace(active=True,username='example',exp=int(time.time())+60,scope='resources.admin:*')
    client=SimpleNamespace(security=SimpleNamespace(oauth_client=SimpleNamespace(introspect_token=lambda _:response)))
    class Context:
        def __enter__(self): return client
        def __exit__(self,*_): pass
    api=SimpleNamespace(_authenticated=True,
        config_values={'auth_method':'ACCESS_TOKEN','username':'example','token':'child-fixture'},
        build_kaggle_client=Context)
    monkeypatch.delenv('GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN',raising=False)
    assert not _authorized_readback_token(api,'example')
    monkeypatch.setenv('GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN','true')
    assert _authorized_readback_token(api,'example')
    assert not _read_only_personal_scopes(api,'example')
    for scope,exp in [('resources.admin:123',int(time.time())+60),('resources.admin:*',int(time.time())+1000),
                      ('resources.admin:*',int(time.time())-1)]:
        response.scope,response.exp=scope,exp
        assert not _authorized_readback_token(api,'example')


def test_active_scoped_personal_token_without_expiration_is_accepted():
    import time
    from contextlib import nullcontext
    from kagglesdk.security.types.oauth_service import IntrospectTokenResponse
    from owner_kaggle_readback_entrypoint import _read_only_personal_scopes, _authorized_personal_scopes
    from owner_kaggle_token_guard import DATASET_WRITE_SCOPES, active_personal_token, require_owner_kaggle_write_token

    response = IntrospectTokenResponse()
    response.active, response.username = True, 'unjunoorg'
    response.scope = 'datasets.get:* kernels.get:*'
    # SDK 2.2.5 represents an absent exp as _exp=None and publicly reports 0.
    assert response._exp is None and response.exp == 0
    assert active_personal_token(SimpleNamespace(active=True, exp=None)) is False
    assert active_personal_token(response, now=-1) is False
    client = SimpleNamespace(security=SimpleNamespace(oauth_client=SimpleNamespace(introspect_token=lambda _: response)))
    api = SimpleNamespace(_authenticated=True,
        config_values={'auth_method':'ACCESS_TOKEN', 'username':'unjunoorg', 'token':'test-only'},
        build_kaggle_client=lambda: nullcontext(client))
    assert _read_only_personal_scopes(api, 'unjunoorg') is True
    assert _read_only_personal_scopes(api, 'other') is False
    response.scope = 'datasets.get:* kernels.get:* kernels.execute:*'
    assert _read_only_personal_scopes(api, 'unjunoorg') is False
    response.scope = 'dataset_versions.create:*'
    assert _authorized_personal_scopes(api, 'unjunoorg') is True
    assert require_owner_kaggle_write_token(client, 'unjunoorg', 'test-only',
                                            required_scopes=DATASET_WRITE_SCOPES) is None
    # An explicit zero or past expiry remains rejected despite active=true.
    for expired in (0, int(time.time()) - 1):
        response.exp = expired
        assert _authorized_personal_scopes(api, 'unjunoorg') is False
        with pytest.raises(ValueError, match='kaggle_write_identity_unverified'):
            require_owner_kaggle_write_token(client, 'unjunoorg', 'test-only', required_scopes=DATASET_WRITE_SCOPES)
    response.exp = int(time.time()) + 600
    assert _authorized_personal_scopes(api, 'unjunoorg') is True
    response.active = False
    assert _authorized_personal_scopes(api, 'unjunoorg') is False


def test_outputs_only_bounded_verified_json(monkeypatch, capsys):
    def fake_readback(_api, _args):
        print('untrusted provider output')
        print('untrusted provider error', file=sys.stderr)
        return {'state': 'submitted', 'version': 1, 'binding_verified': True}
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.run_readback', fake_readback)
    monkeypatch.setattr('owner_kaggle_readback_entrypoint._read_only_personal_scopes', lambda *_: True)
    limits = []
    assert main(ARGS, api_factory=lambda: object(), apply_limits=lambda: limits.append(True)) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {'state': 'submitted', 'version': 1, 'binding_verified': True}
    assert captured.err == '' and limits == [True]


def test_provider_errors_do_not_expose_exception_details(monkeypatch, capsys):
    def fail(*_args):
        raise RuntimeError('sensitive-provider-error')
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.run_readback', fail)
    monkeypatch.setattr('owner_kaggle_readback_entrypoint._read_only_personal_scopes', lambda *_: True)
    assert main(ARGS, api_factory=lambda: object(), apply_limits=lambda: None) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {'state': 'error', 'reason': 'PROVIDER_READBACK_FAILED'}
    assert captured.err == '' and 'sensitive-provider-error' not in captured.out


def test_oversized_result_is_not_returned(monkeypatch, capsys):
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.run_readback', lambda *_: {'output': 'x' * 9000})
    monkeypatch.setattr('owner_kaggle_readback_entrypoint._read_only_personal_scopes', lambda *_: True)
    assert main(ARGS, api_factory=lambda: object(), apply_limits=lambda: None) == 1
    assert json.loads(capsys.readouterr().out)['reason'] == 'PROVIDER_READBACK_FAILED'


def test_invalid_read_scope_never_reads_provider_resources(monkeypatch, capsys):
    monkeypatch.setattr('owner_kaggle_readback_entrypoint._read_only_personal_scopes', lambda *_: False)
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.run_readback', lambda *_: pytest.fail('must not read'))
    assert main(ARGS, api_factory=lambda: object(), apply_limits=lambda: None) == 1
    assert json.loads(capsys.readouterr().out)['reason'] == 'PROVIDER_READBACK_FAILED'


def test_invalid_input_never_constructs_provider_client(capsys):
    calls = []
    invalid = ['dataset', '--owner', 'example', '--run-id', 'a' * 32, '--version', '1',
               '--source-sha256', 'invalid', '--wheelhouse-sha256', 'b' * 64]
    assert main(invalid, api_factory=lambda: calls.append(True), apply_limits=lambda: None) == 1
    assert calls == []
    assert json.loads(capsys.readouterr().out)['reason'] == 'PROVIDER_READBACK_FAILED'


def test_output_readback_checks_bound_kernel_before_fetching_results(monkeypatch):
    calls = []
    args = SimpleNamespace(operation='output', owner='example', run_id='a' * 32, version=1,
        runner_sha256='b' * 64, accelerator='NvidiaTeslaT4', artifact_paths=['artifacts/report.txt'])
    def verify_kernel(**kwargs):
        calls.append(('kernel', kwargs['runner_sha256'], kwargs['version']))
        return {'state': 'submitted', 'binding_verified': True, 'version': 1, 'private': True,
                'runner_sha256': 'b' * 64, 'kernel_id': 'example/gc-run-' + 'a' * 32,
                'dataset_id': 'example/gc-source-' + 'a' * 32}
    def read_output(_api, **kwargs):
        assert calls == [('kernel', 'b' * 64, 1)]
        calls.append(('output', kwargs['artifact_paths']))
        return {'state': 'completed_gpu_unverified', 'gpu_used': None}
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.verify_private_kernel_contents', verify_kernel)
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.read_owner_kaggle_output_streamed', read_output)
    result = run_readback(object(), args)
    assert result['state'] == 'completed_gpu_unverified'
    assert result['kernel_id'] == 'example/gc-run-' + 'a' * 32
    assert result['runner_sha256'] == 'b' * 64 and result['binding_verified'] is True
    assert calls[-1] == ('output', ['artifacts/report.txt'])


def test_output_readback_does_not_fetch_after_kernel_mismatch(monkeypatch):
    args = SimpleNamespace(operation='output', owner='example', run_id='a' * 32, version=1,
        runner_sha256='b' * 64, accelerator='NvidiaTeslaT4', artifact_paths=[])
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.verify_private_kernel_contents',
                        lambda **_: (_ for _ in ()).throw(ValueError('mismatch')))
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.read_owner_kaggle_output_streamed',
                        lambda *a, **kw: pytest.fail('output must not be fetched'))
    with pytest.raises(ValueError):
        run_readback(object(), args)


def test_chunk_is_read_only_after_exact_kernel_verification(monkeypatch):
    args = SimpleNamespace(operation='chunk', owner='example', run_id='a' * 32, version=1,
        runner_sha256='b' * 64, accelerator='NvidiaTeslaT4', artifact_paths=[],
        descriptor={'filename': 'checkpoint.pt', 'size_bytes': 3, 'sha256': 'c' * 64}, offset=0, max_bytes=3)
    calls = []
    def verify_kernel(**_):
        calls.append('kernel')
        return {'state': 'submitted', 'binding_verified': True, 'version': 1, 'private': True,
                'runner_sha256': args.runner_sha256, 'kernel_id': 'example/gc-run-' + args.run_id,
                'dataset_id': 'example/gc-source-' + args.run_id}
    def read_chunk(_api, **_):
        assert calls == ['kernel']
        return {'offset': 0, 'next_offset': 3, 'data': 'YWJj', 'eof': True,
                'size_bytes': 3, 'sha256': 'c' * 64, 'integrity': 'unverified_until_full_file_sha256_matches'}
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.verify_private_kernel_contents', verify_kernel)
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.read_owner_kaggle_chunk', read_chunk)
    value = run_readback(object(), args)
    assert value['chunk']['data'] == 'YWJj' and value['kernel_id'] == 'example/gc-run-' + args.run_id


@pytest.mark.parametrize('provider_state,expected', [('queued', 'staging'), ('pending', 'staging'),
    ('running', 'running'), ('complete', 'cleanup_pending'), ('error', 'cleanup_pending'),
    ('cancelled', 'cleanup_pending')])
def test_status_checks_exact_kernel_and_never_infers_cleanup(monkeypatch, provider_state, expected):
    args = SimpleNamespace(operation='status', owner='example', run_id='a' * 32, version=1,
        runner_sha256='b' * 64, accelerator='NvidiaTeslaT4')
    kernel = 'example/gc-run-' + args.run_id
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.verify_private_kernel_contents', lambda **_: {
        'state': 'submitted', 'binding_verified': True, 'version': 1, 'private': True,
        'runner_sha256': args.runner_sha256, 'kernel_id': kernel, 'dataset_id': 'example/gc-source-' + args.run_id})
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.observe_private_kernel', lambda *_a, **_kw: {
        'kernel_id': kernel, 'versionNumber': 1, 'private': True, 'status': provider_state})
    value = run_readback(object(), args)
    assert value['state'] == expected and value['provider_state'] == provider_state
    assert 'cleanup' not in value and 'gpu_used' not in value and 'gpu_reservation' not in value

    from datetime import timedelta
    args.operation = 'release'
    quota = SimpleNamespace(total_time_allowed=timedelta(hours=30), time_used=timedelta(hours=3))
    calls = []
    api = SimpleNamespace(_authenticated=True, config_values={'auth_method':'ACCESS_TOKEN','username':args.owner},
        quota_view=lambda: calls.append(1) or SimpleNamespace(gpu_quota=quota))
    assert run_readback(api, args)['gpu_reservation'] == 'unknown'
    for reserved, expected_quota in ((timedelta(0), 'none'), (timedelta(microseconds=1), 'present'),
            (timedelta(seconds=-1), 'unknown'), (None, 'unknown'), (False, 'unknown'), (0, 'unknown')):
        quota.time_reserved = reserved
        assert run_readback(api, args) == {**value, 'gpu_reservation':
            expected_quota if provider_state == 'complete' else 'unknown'}
    assert len(calls) == (7 if provider_state == 'complete' else 0)
    quota.time_reserved = timedelta(0)
    api.config_values['username'] = 'other'
    assert run_readback(api, args)['gpu_reservation'] == 'unknown'
    assert len(calls) == (7 if provider_state == 'complete' else 0)


def test_invalid_chunk_binding_never_contacts_provider(monkeypatch):
    args = SimpleNamespace(operation='chunk', owner='example', run_id='a' * 32, version=1,
        runner_sha256='b' * 64, accelerator='NvidiaTeslaT4', artifact_paths=[],
        descriptor={'filename': '../secret', 'size_bytes': 3, 'sha256': 'c' * 64}, offset=0, max_bytes=3)
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.verify_private_kernel_contents',
                        lambda **_: pytest.fail('provider must not be contacted'))
    with pytest.raises(ValueError):
        run_readback(object(), args)


def test_page_read_requires_aligned_exact_internal_range(monkeypatch):
    page = 960 * 1024
    args = SimpleNamespace(operation='page', owner='example', run_id='a' * 32, version=1,
        runner_sha256='b' * 64, accelerator='NvidiaTeslaT4', artifact_paths=[],
        descriptor={'filename': 'checkpoint.pt', 'size_bytes': page, 'sha256': 'c' * 64}, offset=0, max_bytes=page)
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.verify_private_kernel_contents', lambda **_: {
        'state': 'submitted', 'binding_verified': True, 'version': 1, 'private': True,
        'runner_sha256': args.runner_sha256, 'kernel_id': 'example/gc-run-' + args.run_id,
        'dataset_id': 'example/gc-source-' + args.run_id})
    calls = []
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.read_owner_kaggle_chunk',
        lambda _api, **kw: calls.append(kw) or {'offset': 0})
    assert run_readback(object(), args)['chunk'] == {'offset': 0}
    assert calls[0]['internal_page'] is True
    args.offset = 1
    with pytest.raises(ValueError):
        run_readback(object(), args)


def test_page_entrypoint_preserves_bounded_page_output(monkeypatch, capsys):
    page = 960 * 1024
    descriptor = {'filename': 'checkpoint.pt', 'size_bytes': page, 'sha256': 'c' * 64}
    args = ['page', '--owner', 'example', '--run-id', 'a' * 32, '--version', '1',
        '--runner-sha256', 'b' * 64, '--accelerator', 'NvidiaTeslaT4',
        '--descriptor', json.dumps(descriptor), '--offset', '0', '--max-bytes', str(page)]
    monkeypatch.setattr('owner_kaggle_readback_entrypoint._read_only_personal_scopes', lambda *_: True)
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.run_readback', lambda *_: {'data': 'x' * (page * 4 // 3)})
    assert main(args, api_factory=lambda: object(), apply_limits=lambda: None) == 0
    assert len(json.loads(capsys.readouterr().out)['data']) == page * 4 // 3


def test_quota_uses_authenticated_user_gpu_allowance_and_rounds_down(capsys):
    from datetime import timedelta
    quota = SimpleNamespace(gpu_quota=SimpleNamespace(total_time_allowed=timedelta(seconds=3600),
                                                      time_used=timedelta(seconds=30, microseconds=250000)))
    api = SimpleNamespace(quota_view=lambda: quota, _authenticated=True,
                          config_values={'auth_method': 'ACCESS_TOKEN', 'username': 'example'})
    assert main(['quota', '--owner', 'example'], api_factory=lambda: api, apply_limits=lambda: None) == 0
    assert json.loads(capsys.readouterr().out) == {'state': 'ok', 'remaining_seconds': 3569, 'personal_namespace_verified': True, 'personal_dataset_scopes_verified': False}
    for changes in ({'username': 'organization'}, {'auth_method': 'LEGACY_API_KEY'}, {'username': None}):
        api.config_values = {'auth_method': 'ACCESS_TOKEN', 'username': 'example', **changes}
        assert main(['quota', '--owner', 'example'], api_factory=lambda: api, apply_limits=lambda: None) == 0
        assert json.loads(capsys.readouterr().out)['personal_namespace_verified'] is False


def test_quota_requires_active_unexpired_explicit_personal_scopes(capsys):
    from datetime import timedelta
    import time
    from contextlib import nullcontext
    required = ['dataset_versions.create:*']
    response = SimpleNamespace(active=True, username='example', exp=int(time.time()) + 600, scope=' '.join(required))
    seen = []
    client = SimpleNamespace(security=SimpleNamespace(oauth_client=SimpleNamespace(
        introspect_token=lambda req: seen.append(req.token) or response)))
    quota = SimpleNamespace(gpu_quota=SimpleNamespace(total_time_allowed=timedelta(seconds=600), time_used=timedelta()))
    api = SimpleNamespace(quota_view=lambda: quota, _authenticated=True,
        config_values={'auth_method': 'ACCESS_TOKEN', 'username': 'example', 'token': 'private-test-token'},
        build_kaggle_client=lambda: nullcontext(client))
    def call():
        assert main(['quota', '--owner', 'example'], api_factory=lambda: api, apply_limits=lambda: None) == 0
        output = capsys.readouterr().out
        assert 'private-test-token' not in output
        return json.loads(output)['personal_dataset_scopes_verified']
    assert call() is True and seen == ['private-test-token']
    for field, invalid in [('scope', ''), ('scope', 'dataset_versions.create:123'),
                           ('scope', ' '.join(required) + ' resources.admin:*'),
                           ('scope', 'resources.admin:12345'),
                           ('scope', ' '.join(required) + ' malformed'), ('active', False),
                           ('username', 'organization'), ('exp', 1)]:
        old = getattr(response, field)
        setattr(response, field, invalid)
        assert call() is False
        setattr(response, field, old)
    client.security.oauth_client.introspect_token = lambda _: (_ for _ in ()).throw(RuntimeError('hidden provider error'))
    assert call() is False


def test_kernel_token_preflight_only_accepts_exact_active_personal_scope(capsys):
    import time
    from contextlib import nullcontext
    from owner_kaggle_token_guard import KERNEL_WRITE_SCOPES
    response = SimpleNamespace(active=True, username='example', exp=int(time.time())+600,
                               scope=' '.join(sorted(KERNEL_WRITE_SCOPES)))
    client = SimpleNamespace(security=SimpleNamespace(oauth_client=SimpleNamespace(introspect_token=lambda _: response)))
    api = SimpleNamespace(_authenticated=True,
        config_values={'auth_method':'ACCESS_TOKEN','username':'example','token':'private-test-token'},
        build_kaggle_client=lambda:nullcontext(client))
    def call():
        assert main(['kernel_token','--owner','example'], api_factory=lambda:api, apply_limits=lambda:None) == 0
        output = capsys.readouterr().out
        assert 'private-test-token' not in output
        return json.loads(output)['personal_kernel_scopes_verified']
    assert call() is True
    for field, value in [('username','other'),('active',False),('exp',1),
                         ('scope',response.scope+' dataset_versions.create:*'),
                         ('scope','resources.admin:12345')]:
        old=getattr(response,field);setattr(response,field,value)
        assert call() is False
        setattr(response,field,old)


def test_quota_missing_or_invalid_is_not_reported_available(capsys):
    from datetime import timedelta
    for quota in (None, SimpleNamespace(total_time_allowed='3600', time_used=timedelta()),
                  SimpleNamespace(total_time_allowed=timedelta(days=-1), time_used=timedelta())):
        api = SimpleNamespace(quota_view=lambda: SimpleNamespace(gpu_quota=quota))
        assert main(['quota', '--owner', 'example'], api_factory=lambda: api, apply_limits=lambda: None) == 1
        assert json.loads(capsys.readouterr().out)['reason'] == 'PROVIDER_READBACK_FAILED'


def test_quota_rejects_missing_account_or_run_arguments(capsys):
    calls = []
    assert main(['quota', '--owner', 'example', '--run-id', 'a' * 32], api_factory=lambda: calls.append(True), apply_limits=lambda: None) == 1
    assert calls == []
    assert json.loads(capsys.readouterr().out)['reason'] == 'PROVIDER_READBACK_FAILED'


def test_dataset_discovery_requires_first_private_version_and_verifies_content(monkeypatch):
    args = SimpleNamespace(operation='dataset_discover', owner='example', run_id='a' * 32, version=None,
        source_sha256='b' * 64, wheelhouse_sha256='c' * 64)
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.verify_private_dataset',
        lambda *_: {'version': 1, 'private': True, 'status': 'ready'})
    seen = []
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.verify_dataset_streamed',
        lambda _api, **kw: seen.append(kw) or {'state': 'verified'})
    assert run_readback(object(), args) == {'state': 'verified'}
    assert seen[0]['version'] == 1 and seen[0]['source_sha256'] == 'b' * 64
    args.version = None
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.verify_private_dataset', lambda *_: {'version': 2})
    with pytest.raises(ValueError):
        run_readback(object(), args)
