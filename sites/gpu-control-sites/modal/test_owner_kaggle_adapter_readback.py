import asyncio
import hashlib
import hmac
import json
import time
from types import SimpleNamespace

import pytest
from starlette.requests import Request

import provider_adapter as adapter
from canonical_json import canonical_json_bytes
from owner_kaggle_adapter_readback import (bounded_chunk_scratch, validate_kaggle_chunk_request,
    validate_kaggle_status_request, validate_kaggle_checkpoint_export_request)


def request_args():
    run, fingerprint = 'a' * 32, 'b' * 64
    plan = {'run_id': run, 'provider': 'kaggle', 'execution_kind': 'owner_selected_python',
        'kaggle_owner': 'unjunoorg', 'accelerator': 'NvidiaTeslaT4', 'commit': 'c' * 40,
        'manifest': {'task': 'train', 'outputs': ['metrics.json', 'checkpoint/checkpoint.pt', 'artifacts/report.txt']}}
    descriptor = {'filename': 'checkpoint.pt', 'size_bytes': 3, 'sha256': 'd' * 64}
    receipt = {'owner': 'owner', 'run_id': run, 'fingerprint': fingerprint, 'commit': plan['commit'],
        'account': 'unjunoorg', 'version': 1, 'accelerator': plan['accelerator'],
        'runner_sha256': 'e' * 64, 'artifact_paths': ['artifacts/report.txt'], 'descriptor': descriptor}
    return {'run_id': run, 'plan_fingerprint': fingerprint, 'approved_plan': plan,
            'kaggle_receipt': receipt, 'offset': 0, 'max_bytes': 3}


def test_signed_site_receipt_is_strictly_bound_to_plan_and_owner():
    args = request_args()
    result = validate_kaggle_chunk_request('owner', 'training_checkpoint', args, account='unjunoorg')
    assert result['operation'] == 'chunk' and result['run_id'] == args['run_id']
    assert result['descriptor'] == args['kaggle_receipt']['descriptor']
    with pytest.raises(ValueError):
        validate_kaggle_chunk_request('other', 'training_checkpoint', args, account='unjunoorg')
    with pytest.raises(ValueError):
        validate_kaggle_chunk_request('owner', 'training_artifact', args, account='unjunoorg')


def test_export_receipt_binds_server_repo_plan_and_javascript_digest():
    args=request_args()
    args['approved_plan'].update(paid_fallback_allowed=False,provider_max_cost_microusd=0)
    del args['offset']; del args['max_bytes']
    args.update(artifact_repo='example/private',
                export_binding='de7b5ab9a4c4dc6142c4250302f036bdef95df563583659e2865f21ee55ade02')
    result=validate_kaggle_checkpoint_export_request('owner',args,account='unjunoorg',artifact_repo='example/private')
    assert result['operation']=='checkpoint_export' and result['descriptor']==args['kaggle_receipt']['descriptor']
    assert result['source_sha']=='c'*40 and result['export_binding']==args['export_binding']
    with pytest.raises(ValueError):
        validate_kaggle_checkpoint_export_request('other',args,account='unjunoorg',artifact_repo='example/private')
    with pytest.raises(ValueError):
        validate_kaggle_checkpoint_export_request('owner',args,account='unjunoorg',artifact_repo='example/other')
    for change in [
        {'export_binding':'f'*64}, {'artifact_repo':'example/other'}, {'offset':0},
        {'approved_plan':{**args['approved_plan'],'paid_fallback_allowed':True}},
        {'approved_plan':{**args['approved_plan'],'provider_max_cost_microusd':1}},
        {'kaggle_receipt':{**args['kaggle_receipt'],'runner_sha256':'invalid'}},
        {'kaggle_receipt':{**args['kaggle_receipt'],'descriptor':{**args['kaggle_receipt']['descriptor'],'sha256':'f'*64}}},
    ]:
        with pytest.raises(ValueError):
            validate_kaggle_checkpoint_export_request('owner',{**args,**change},account='unjunoorg',artifact_repo='example/private')


def test_owner_page_request_is_bound_and_disabled_by_default(monkeypatch):
    args = request_args()
    args['kaggle_receipt']['descriptor']['size_bytes'] = 960 * 1024
    args['max_bytes'] = 960 * 1024
    args['kaggle_page'] = True
    assert validate_kaggle_chunk_request('owner', 'training_checkpoint', args, account='unjunoorg')['operation'] == 'page'
    with pytest.raises(ValueError):
        validate_kaggle_chunk_request('other', 'training_checkpoint', args, account='unjunoorg')
    monkeypatch.delenv('OWNER_KAGGLE_PAGE_READ_ENABLED', raising=False)
    monkeypatch.setattr(adapter, '_isolated_owner_kaggle_readback', lambda **_: pytest.fail('page reads disabled'))
    with pytest.raises(RuntimeError, match='page_read_disabled'):
        adapter._dispatch_owner_kaggle_chunk('owner', 'training_checkpoint', args)


def test_signed_enabled_page_response_remains_bounded_and_owner_bound(monkeypatch):
    args = request_args()
    args['kaggle_receipt']['descriptor']['size_bytes'] = 960 * 1024
    args['max_bytes'] = 960 * 1024
    args['kaggle_page'] = True
    now, key = int(time.time()), b'x' * 32
    raw = canonical_json_bytes({'version': 1, 'key_id': 'test-key', 'owner': 'owner',
        'tool': 'training_checkpoint', 'arguments': args, 'nonce': '8' * 32,
        'issued_at': now, 'expires_at': now + 60})
    monkeypatch.setenv('OWNER_KAGGLE_PAGE_READ_ENABLED', 'true')
    monkeypatch.setattr(adapter, '_auth_key', lambda: ('test-key', key))
    monkeypatch.setattr(adapter, 'nonce_store', type('Store', (), {'put': lambda *a, **kw: True})())
    monkeypatch.setattr(adapter, '_isolated_owner_kaggle_readback',
                        lambda **options: {'state': 'succeeded', 'data': 'x' * (960 * 1024 * 4 // 3)})
    async def receive(): return {'type': 'http.request', 'body': raw, 'more_body': False}
    signature = hmac.new(key, raw, hashlib.sha256).hexdigest()
    request = Request({'type': 'http', 'method': 'POST', 'path': '/internal/sites/v1/tools/training_checkpoint',
        'headers': [(b'x-gpu-control-sites-signature', signature.encode())]}, receive)
    assert asyncio.run(adapter.invoke('training_checkpoint', request))['state'] == 'succeeded'


def test_status_receipt_is_bound_to_owner_plan_account_and_version():
    args = request_args()
    receipt = {key: value for key, value in args['kaggle_receipt'].items() if key not in ('artifact_paths', 'descriptor')}
    args = {key: value for key, value in args.items() if key not in ('kaggle_receipt', 'offset', 'max_bytes')}
    args['kaggle_status_receipt'] = receipt
    result = validate_kaggle_status_request('owner', args, account='unjunoorg')
    assert result['operation'] == 'status' and result['runner_sha256'] == receipt['runner_sha256']
    release = {**args, 'kaggle_release_check': True}
    assert validate_kaggle_status_request('owner', release, account='unjunoorg') == {**result, 'operation':'release'}
    for wrong in (False, 1, 'true', None):
        with pytest.raises(ValueError):
            validate_kaggle_status_request('owner', {**args, 'kaggle_release_check': wrong}, account='unjunoorg')
    with pytest.raises(ValueError):
        validate_kaggle_status_request('owner', {**release, 'gpu_reservation': 'none'}, account='unjunoorg')
    with pytest.raises(ValueError):
        validate_kaggle_status_request('other', args, account='unjunoorg')
    receipt['version'] = 2
    with pytest.raises(ValueError):
        validate_kaggle_status_request('owner', args, account='unjunoorg')


def test_output_receipt_is_bound_and_disabled_by_default(monkeypatch):
    from owner_kaggle_adapter_readback import validate_kaggle_output_request
    args = request_args()
    receipt = {key:value for key,value in args['kaggle_receipt'].items() if key != 'descriptor'}
    args = {key:value for key,value in args.items() if key not in ('kaggle_receipt','offset','max_bytes')}
    args['kaggle_output_receipt'] = receipt
    assert validate_kaggle_output_request('owner', args, account='unjunoorg')['operation'] == 'output'
    with pytest.raises(ValueError):
        validate_kaggle_output_request('other', args, account='unjunoorg')
    receipt['artifact_paths'] = ['artifacts/other.txt']
    with pytest.raises(ValueError):
        validate_kaggle_output_request('owner', args, account='unjunoorg')
    receipt['artifact_paths'] = ['artifacts/report.txt']
    monkeypatch.delenv('OWNER_KAGGLE_OUTPUT_READ_ENABLED', raising=False)
    monkeypatch.setattr(adapter, '_isolated_owner_kaggle_readback', lambda **_: pytest.fail('must not read'))
    with pytest.raises(RuntimeError, match='output_read_disabled'):
        adapter._dispatch_owner_kaggle_output('owner', args)


def test_output_checkpoint_requirement_is_derived_from_bound_manifest():
    from owner_kaggle_adapter_readback import validate_kaggle_output_request
    args = request_args()
    receipt = {key:value for key,value in args['kaggle_receipt'].items() if key != 'descriptor'}
    args = {key:value for key,value in args.items() if key not in ('kaggle_receipt','offset','max_bytes')}
    args['kaggle_output_receipt'] = receipt
    args['approved_plan']['manifest'] = {'task':'evaluate','outputs':['metrics.json','artifacts/report.txt']}
    assert validate_kaggle_output_request('owner', args, account='unjunoorg')['require_checkpoint'] is False
    args['approved_plan']['manifest']['task'] = 'train'
    with pytest.raises(ValueError):
        validate_kaggle_output_request('owner', args, account='unjunoorg')


def test_signed_output_request_reaches_only_bound_read_only_worker(monkeypatch):
    args = request_args()
    receipt = {key:value for key,value in args['kaggle_receipt'].items() if key != 'descriptor'}
    args = {key:value for key,value in args.items() if key not in ('kaggle_receipt','offset','max_bytes')}
    args['kaggle_output_receipt'] = receipt
    key, now = b'x' * 32, int(time.time())
    raw = canonical_json_bytes({'version':1,'key_id':'test-key','owner':'owner','tool':'training_status',
        'arguments':args,'nonce':'9'*32,'issued_at':now,'expires_at':now+60})
    monkeypatch.setattr(adapter, '_auth_key', lambda:('test-key',key))
    monkeypatch.setattr(adapter, 'nonce_store', type('Store',(),{'put':lambda *a,**kw:True})())
    monkeypatch.setenv('OWNER_KAGGLE_OUTPUT_READ_ENABLED','true')
    seen=[]
    monkeypatch.setattr(adapter, '_isolated_owner_kaggle_readback', lambda **kw:seen.append(kw) or {'state':'completed_gpu_unverified'})
    async def receive(): return {'type':'http.request','body':raw,'more_body':False}
    signature=hmac.new(key,raw,hashlib.sha256).hexdigest()
    request=Request({'type':'http','method':'POST','path':'/internal/sites/v1/tools/training_status',
        'headers':[(b'x-gpu-control-sites-signature',signature.encode())]},receive)
    assert asyncio.run(adapter.invoke('training_status',request))['state'] == 'completed_gpu_unverified'
    assert seen[0]['operation'] == 'output' and seen[0]['run_id'] == args['run_id']
    assert seen[0]['artifact_paths'] == ['artifacts/report.txt']


@pytest.mark.parametrize('part,field,value', [
    ('receipt', 'run_id', 'f' * 32), ('receipt', 'fingerprint', 'f' * 64),
    ('receipt', 'commit', 'f' * 40), ('receipt', 'account', 'other'),
    ('receipt', 'runner_sha256', 'bad'), ('receipt', 'artifact_paths', ['artifacts/other.txt']),
    ('plan', 'provider', 'modal'), ('plan', 'run_id', 'f' * 32),
])
def test_forged_receipt_or_plan_never_reaches_worker(part, field, value):
    args = request_args()
    args['kaggle_receipt' if part == 'receipt' else 'approved_plan'][field] = value
    with pytest.raises(ValueError):
        validate_kaggle_chunk_request('owner', 'training_checkpoint', args, account='unjunoorg')


def test_http_delegation_routes_signed_kaggle_receipt_without_modal_fallback(monkeypatch):
    args = request_args()
    key = b'x' * 32
    now = int(time.time())
    payload = {'version': 1, 'key_id': 'test-key', 'owner': 'owner', 'tool': 'training_checkpoint',
        'arguments': args, 'nonce': '1' * 32, 'issued_at': now, 'expires_at': now + 60}
    raw = canonical_json_bytes(payload)
    signature = hmac.new(key, raw, hashlib.sha256).hexdigest()
    monkeypatch.setattr(adapter, '_auth_key', lambda: ('test-key', key))
    monkeypatch.setattr(adapter, 'nonce_store', type('Store', (), {'put': lambda *a, **kw: True})())
    seen = []
    monkeypatch.setattr(adapter, '_dispatch_owner_kaggle_chunk',
        lambda owner, tool, values: seen.append((owner, tool, values)) or {'state': 'succeeded'})
    monkeypatch.setattr(adapter, '_dispatch_custom_training', lambda *a, **k: pytest.fail('wrong provider'))
    monkeypatch.setattr(adapter, 'submission_store', type('Store', (), {
        'get': lambda *a, **k: pytest.fail('Kaggle read must not query the Modal training journal')})())
    async def receive():
        return {'type': 'http.request', 'body': raw, 'more_body': False}
    request = Request({'type': 'http', 'method': 'POST', 'path': '/internal/sites/v1/tools/training_checkpoint',
        'headers': [(b'x-gpu-control-sites-signature', signature.encode())]}, receive)
    response = asyncio.run(adapter.invoke('training_checkpoint', request))
    assert response == {'state': 'succeeded'} and len(seen) == 1


def test_signed_status_routes_to_exact_kaggle_reader(monkeypatch, tmp_path):
    args = request_args()
    receipt = {key: value for key, value in args['kaggle_receipt'].items() if key not in ('artifact_paths', 'descriptor')}
    args = {key: value for key, value in args.items() if key not in ('kaggle_receipt', 'offset', 'max_bytes')}
    args['kaggle_status_receipt'] = receipt
    key, now = b'x' * 32, int(time.time())
    payload = {'version': 1, 'key_id': 'test-key', 'owner': 'owner', 'tool': 'training_status',
        'arguments': args, 'nonce': '4' * 32, 'issued_at': now, 'expires_at': now + 60}
    raw = canonical_json_bytes(payload)
    signature = hmac.new(key, raw, hashlib.sha256).hexdigest()
    monkeypatch.setattr(adapter, '_auth_key', lambda: ('test-key', key))
    monkeypatch.setattr(adapter, 'nonce_store', type('Store', (), {'put': lambda *a, **kw: True})())
    monkeypatch.setattr(adapter, '_linux_readback_ready', lambda: True)
    monkeypatch.setattr(adapter, 'bounded_chunk_scratch', lambda: str(tmp_path))
    calls = []
    monkeypatch.setattr(adapter, '_isolated_owner_kaggle_readback', lambda **kw: calls.append(kw) or {
        'state': 'running', 'provider_state': 'running'})
    monkeypatch.setattr(adapter, 'submission_store', type('Store', (), {
        'get': lambda *a, **k: pytest.fail('wrong provider journal')})())
    async def receive():
        return {'type': 'http.request', 'body': raw, 'more_body': False}
    request = Request({'type': 'http', 'method': 'POST', 'path': '/internal/sites/v1/tools/training_status',
        'headers': [(b'x-gpu-control-sites-signature', signature.encode())]}, receive)
    value = asyncio.run(adapter.invoke('training_status', request))
    assert value['state'] == 'running' and calls[0]['operation'] == 'status'
    assert calls[0]['run_id'] == args['run_id']


def test_invalid_hmac_never_reaches_kaggle_reader(monkeypatch):
    args = request_args()
    now = int(time.time())
    raw = canonical_json_bytes({'version': 1, 'key_id': 'test-key', 'owner': 'owner', 'tool': 'training_checkpoint',
        'arguments': args, 'nonce': '1' * 32, 'issued_at': now, 'expires_at': now + 60})
    monkeypatch.setattr(adapter, '_auth_key', lambda: ('test-key', b'x' * 32))
    monkeypatch.setattr(adapter, '_dispatch_owner_kaggle_chunk', lambda *a: pytest.fail('must not read'))
    async def receive():
        return {'type': 'http.request', 'body': raw, 'more_body': False}
    request = Request({'type': 'http', 'method': 'POST', 'path': '/internal/sites/v1/tools/training_checkpoint',
        'headers': [(b'x-gpu-control-sites-signature', ('0' * 64).encode())]}, receive)
    response = asyncio.run(adapter.invoke('training_checkpoint', request))
    assert response.status_code == 401


def test_signed_request_reaches_bound_fixed_readback_worker(monkeypatch, tmp_path):
    args = request_args()
    key = b'x' * 32
    now = int(time.time())
    payload = {'version': 1, 'key_id': 'test-key', 'owner': 'owner', 'tool': 'training_checkpoint',
        'arguments': args, 'nonce': '2' * 32, 'issued_at': now, 'expires_at': now + 60}
    raw = canonical_json_bytes(payload)
    signature = hmac.new(key, raw, hashlib.sha256).hexdigest()
    monkeypatch.setattr(adapter, '_auth_key', lambda: ('test-key', key))
    monkeypatch.setattr(adapter, 'nonce_store', type('Store', (), {'put': lambda *a, **kw: True})())
    monkeypatch.setattr(adapter, '_linux_readback_ready', lambda: True)
    monkeypatch.setattr(adapter, 'bounded_chunk_scratch', lambda: str(tmp_path))
    seen = []
    def readback(**values):
        seen.append(values)
        return {'state': 'succeeded', 'kernel_id': 'unjunoorg/gc-run-' + args['run_id'], 'version': 1,
            'runner_sha256': 'e' * 64, 'binding_verified': True, 'private': True,
            'chunk': {'offset': 0, 'next_offset': 3, 'eof': True, 'data': 'YWJj', 'size_bytes': 3,
                      'sha256': 'd' * 64, 'integrity': 'unverified_until_full_file_sha256_matches'}}
    monkeypatch.setattr(adapter, '_isolated_owner_kaggle_readback', readback)
    monkeypatch.setattr(adapter, 'submission_store', type('Store', (), {
        'get': lambda *a, **k: pytest.fail('wrong provider journal')})())
    async def receive():
        return {'type': 'http.request', 'body': raw, 'more_body': False}
    request = Request({'type': 'http', 'method': 'POST', 'path': '/internal/sites/v1/tools/training_checkpoint',
        'headers': [(b'x-gpu-control-sites-signature', signature.encode())]}, receive)
    result = asyncio.run(adapter.invoke('training_checkpoint', request))
    assert result['chunk']['data'] == 'YWJj'
    assert seen[0]['owner'] == 'unjunoorg' and seen[0]['run_id'] == args['run_id']
    assert seen[0]['runner_sha256'] == 'e' * 64


def test_private_scratch_requires_small_writable_tmpfs(tmp_path):
    mountinfo = tmp_path / 'mountinfo'
    scratch = tmp_path / 'scratch'
    scratch.mkdir()
    mountinfo.write_text(f'1 0 0:1 / {scratch} rw - tmpfs tmpfs rw\n')
    def stats(total, available):
        return lambda _: SimpleNamespace(f_frsize=1024**2, f_blocks=total, f_bavail=available)
    assert bounded_chunk_scratch(path=str(scratch), mountinfo=str(mountinfo), platform='linux',
                                 statvfs=stats(64, 16)) == str(scratch)
    assert bounded_chunk_scratch(path=str(scratch), mountinfo=str(mountinfo), platform='linux',
                                 statvfs=stats(65, 16)) is None
    assert bounded_chunk_scratch(path=str(scratch), mountinfo=str(mountinfo), platform='linux',
                                 statvfs=stats(64, 7)) is None
    mountinfo.write_text(f'1 0 0:1 / {scratch} rw - ext4 disk rw\n')
    assert bounded_chunk_scratch(path=str(scratch), mountinfo=str(mountinfo), platform='linux',
                                 statvfs=stats(64, 16)) is None


def test_adapter_delegates_readback_to_isolated_modal_function(monkeypatch):
    calls = []
    class IsolatedWorker:
        def remote(self, **kwargs):
            calls.append(kwargs)
            return {'state': 'running'}
    monkeypatch.setattr(adapter, 'owner_kaggle_readback_worker', IsolatedWorker(), raising=False)
    monkeypatch.setattr(adapter, 'readback_owner_kaggle', lambda **kwargs: pytest.fail('adapter must not run provider readback locally'))
    result = adapter._isolated_owner_kaggle_readback(operation='status', owner='unjunoorg', run_id='a' * 32)
    assert result == {'state': 'running'}
    assert calls == [{'operation': 'status', 'owner': 'unjunoorg', 'run_id': 'a' * 32}]


def test_readback_fails_closed_when_isolated_worker_not_configured(monkeypatch):
    monkeypatch.setattr(adapter, 'owner_kaggle_readback_worker', None)
    with pytest.raises(RuntimeError, match='isolated_readback_unavailable'):
        adapter._isolated_owner_kaggle_readback(operation='quota', owner='unjunoorg')


def test_quota_and_artifact_read_use_separate_workers(monkeypatch):
    calls = []
    class Worker:
        def __init__(self, name): self.name = name
        def remote(self, **options):
            calls.append((self.name, options['operation']))
            return {'state': 'ok'}
    monkeypatch.setattr(adapter, 'owner_kaggle_quota_worker', Worker('upload'))
    monkeypatch.setattr(adapter, 'owner_kaggle_readback_worker', Worker('read'))
    adapter._isolated_owner_kaggle_readback(operation='quota', owner='example')
    adapter._isolated_owner_kaggle_readback(operation='chunk', owner='example')
    assert calls == [('upload', 'quota'), ('read', 'chunk')]


def test_each_worker_rejects_other_workers_operations(monkeypatch):
    monkeypatch.setattr(adapter, '_run_owner_kaggle_readback_worker', lambda **options: options)
    with pytest.raises(ValueError, match='invalid_readback'):
        adapter._run_owner_kaggle_quota_worker(operation='chunk')
    with pytest.raises(ValueError, match='invalid_readback'):
        adapter._run_owner_kaggle_read_only_worker(operation='quota')
    assert adapter._run_owner_kaggle_quota_worker(operation='quota')['operation'] == 'quota'
    assert adapter._run_owner_kaggle_read_only_worker(operation='chunk')['operation'] == 'chunk'
    assert adapter._run_owner_kaggle_read_only_worker(operation='page')['operation'] == 'page'


def test_chunk_worker_uses_strict_resource_limits(monkeypatch):
    import owner_kaggle_readback_entrypoint as worker
    limits, alarms = {}, []
    monkeypatch.setattr(worker.resource, 'setrlimit', lambda name, values: limits.update({name: values}))
    monkeypatch.setattr(worker.signal, 'alarm', lambda seconds: alarms.append(seconds))
    worker._apply_limits('chunk')
    assert alarms == [15]
    assert limits[worker.resource.RLIMIT_FSIZE] == (3 * 1024**2, 3 * 1024**2)
    assert limits[worker.resource.RLIMIT_AS] == (512 * 1024**2, 512 * 1024**2)


def test_dispatch_and_isolated_worker_enforce_scratch_and_deadline(monkeypatch, tmp_path):
    args = request_args()
    seen = []
    monkeypatch.setattr(adapter, '_isolated_owner_kaggle_readback', lambda **kw: seen.append(kw) or {'state': 'succeeded'})
    assert adapter._dispatch_owner_kaggle_chunk('owner', 'training_checkpoint', args) == {'state': 'succeeded'}
    assert seen[0]['operation'] == 'chunk'
    monkeypatch.setattr(adapter, '_linux_readback_ready', lambda: True)
    monkeypatch.setattr(adapter, 'bounded_chunk_scratch', lambda: str(tmp_path))
    monkeypatch.setattr(adapter, 'readback_owner_kaggle', lambda **kw: kw)
    local = adapter._run_owner_kaggle_readback_worker(operation='quota', owner='unjunoorg')
    assert local['trusted_root'] == str(tmp_path) and local['timeout_seconds'] == 12
    monkeypatch.setattr(adapter, 'bounded_chunk_scratch', lambda: None)
    with pytest.raises(RuntimeError, match='scratch_unavailable'):
        adapter._run_owner_kaggle_readback_worker(operation='quota', owner='unjunoorg')


def test_signed_readiness_reads_user_quota_but_does_not_claim_org_or_image_verified(monkeypatch, tmp_path):
    args = {'owner_kaggle_readiness': {'runtime_seconds': 300}}
    key, now = b'x' * 32, int(time.time())
    raw = canonical_json_bytes({'version': 1, 'key_id': 'test-key', 'owner': 'owner',
        'tool': 'experiment_capabilities', 'arguments': args, 'nonce': '5' * 32,
        'issued_at': now, 'expires_at': now + 60})
    signature = hmac.new(key, raw, hashlib.sha256).hexdigest()
    monkeypatch.setattr(adapter, '_auth_key', lambda: ('test-key', key))
    monkeypatch.setattr(adapter, 'nonce_store', type('Store', (), {'put': lambda *a, **kw: True})())
    monkeypatch.setattr(adapter, 'data_volume', type('Volume', (), {'commit': lambda *_: None})())
    monkeypatch.setattr(adapter, '_linux_readback_ready', lambda: True)
    monkeypatch.setattr(adapter, 'bounded_chunk_scratch', lambda: str(tmp_path))
    monkeypatch.setenv('OWNER_KAGGLE_ADMISSION_ENABLED', 'true')
    monkeypatch.setenv('OWNER_KAGGLE_OUTPUT_READ_ENABLED', 'true')
    monkeypatch.setattr(adapter, '_owner_kaggle_upload_worker_ready', lambda: True)
    monkeypatch.setattr(adapter, '_owner_kaggle_kernel_worker_ready', lambda: True)
    monkeypatch.setattr(adapter, 'owner_kaggle_readback_worker', object())
    monkeypatch.delenv('MODAL_IMAGE_ID', raising=False)
    calls = []
    monkeypatch.setattr(adapter, '_isolated_owner_kaggle_readback', lambda **kw: calls.append(kw) or
                        ({'state':'ok', 'personal_kernel_scopes_verified':True} if kw['operation'] == 'kernel_token' else
                         {'state': 'ok', 'remaining_seconds': 320, 'personal_namespace_verified': True, 'personal_dataset_scopes_verified': True}))
    async def receive():
        return {'type': 'http.request', 'body': raw, 'more_body': False}
    request = Request({'type': 'http', 'method': 'POST', 'path': '/internal/sites/v1/tools/experiment_capabilities',
        'headers': [(b'x-gpu-control-sites-signature', signature.encode())]}, receive)
    result = asyncio.run(adapter.invoke('experiment_capabilities', request))
    readiness = result['machine_state']['owner_kaggle_stage']
    assert readiness['account'] == 'unjunoorg'
    assert sorted(calls, key=lambda item:item['operation']) == [
        {'operation': 'kernel_token', 'owner': adapter.KAGGLE_ACCOUNT},
        {'operation': 'quota', 'owner': adapter.KAGGLE_ACCOUNT}]
    assert readiness['free_quota_available'] is True and readiness['quota_scope'] == 'authenticated_user'
    assert readiness['quota_state'] == 'sufficient'
    assert readiness['personal_namespace_verified'] is True
    assert readiness['personal_dataset_scopes_verified'] is True
    assert readiness['personal_kernel_scopes_verified'] is True
    assert readiness['dataset_sender_ready'] is True
    assert readiness['kernel_sender_ready'] is True
    assert readiness['output_reader_ready'] is True
    assert readiness['account_authorized'] is False and readiness['stage_image_digest'] is None
    assert 'token' not in json.dumps(result)


def test_readiness_skips_quota_if_any_downstream_worker_is_not_ready(monkeypatch):
    monkeypatch.setenv('OWNER_KAGGLE_ADMISSION_ENABLED', 'true')
    monkeypatch.setattr(adapter, '_isolated_owner_kaggle_readback', lambda **_: pytest.fail('must not incur quota call'))
    result = adapter._dispatch_owner_kaggle_readiness({'owner_kaggle_readiness': {'runtime_seconds': 300}})
    assert result['machine_state']['owner_kaggle_stage']['quota_state'] == 'unknown'
    assert result['machine_state']['owner_kaggle_stage']['dataset_sender_ready'] is False


def test_readiness_reports_rate_limit_without_provider_details(monkeypatch):
    monkeypatch.setenv('OWNER_KAGGLE_ADMISSION_ENABLED', 'true')
    monkeypatch.setenv('OWNER_KAGGLE_OUTPUT_READ_ENABLED', 'true')
    monkeypatch.setattr(adapter, '_owner_kaggle_upload_worker_ready', lambda: True)
    monkeypatch.setattr(adapter, '_owner_kaggle_kernel_worker_ready', lambda: True)
    monkeypatch.setattr(adapter, 'owner_kaggle_readback_worker', object())
    def limited(**_):
        raise adapter.KaggleTokenRateLimited(45, 'generate')
    monkeypatch.setattr(adapter, '_isolated_owner_kaggle_readback', limited)
    result = adapter._dispatch_owner_kaggle_readiness({'owner_kaggle_readiness': {'runtime_seconds': 300}})
    state = result['machine_state']['owner_kaggle_stage']
    assert state['credential_state'] == 'rate_limited'
    assert state['credential_retry_after_seconds'] == 45
    assert state['credential_rate_limit_operation'] == 'generate'
    assert state['quota_state'] == 'unknown' and state['free_quota_available'] is False


def test_readiness_reports_scratch_failure_without_exposing_exception(monkeypatch):
    monkeypatch.setenv('OWNER_KAGGLE_ADMISSION_ENABLED', 'true')
    monkeypatch.setenv('OWNER_KAGGLE_OUTPUT_READ_ENABLED', 'true')
    monkeypatch.setattr(adapter, '_owner_kaggle_upload_worker_ready', lambda: True)
    monkeypatch.setattr(adapter, '_owner_kaggle_kernel_worker_ready', lambda: True)
    monkeypatch.setattr(adapter, 'owner_kaggle_readback_worker', object())
    def failed(**_):
        raise RuntimeError('owner_kaggle_scratch_unavailable')
    monkeypatch.setattr(adapter, '_isolated_owner_kaggle_readback', failed)
    result = adapter._dispatch_owner_kaggle_readiness({'owner_kaggle_readiness': {'runtime_seconds': 300}})
    state = result['machine_state']['owner_kaggle_stage']
    assert state['scratch_state'] == 'unavailable'
    assert state['quota_state'] == 'unknown' and state['free_quota_available'] is False
    assert 'owner_kaggle_scratch_unavailable' not in json.dumps(result)


def test_sandbox_readback_is_opt_in_and_requires_ephemeral_control(monkeypatch):
    import owner_kaggle_sandbox_readback
    monkeypatch.setenv('OWNER_KAGGLE_SANDBOX_READBACK_ENABLED', 'true')
    monkeypatch.delenv('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED', raising=False)
    with pytest.raises(RuntimeError, match='sandbox_readback_not_configured'):
        adapter._isolated_owner_kaggle_readback(operation='quota', owner='unjunoorg')
    monkeypatch.setenv('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED', 'true')
    monkeypatch.setenv('MODAL_IMAGE_ID', 'im-12345678')
    monkeypatch.setattr(adapter, '_owner_kaggle_control_secret', lambda *_: 'ephemeral-secret')
    seen = []
    monkeypatch.setattr(owner_kaggle_sandbox_readback, 'sandbox_readback',
                        lambda **kwargs: seen.append(kwargs) or {'state': 'ok'})
    assert adapter._isolated_owner_kaggle_readback(operation='quota', owner='unjunoorg') == {'state': 'ok'}
    assert seen[0]['secret'] == 'ephemeral-secret' and seen[0]['ephemeral_admin'] is True
    assert seen[0]['options'] == {'operation': 'quota', 'owner': 'unjunoorg'}


def test_export_dispatch_is_gated_owner_bound_and_one_shot(monkeypatch):
    import owner_kaggle_export_sandbox
    from test_owner_kaggle_export_entrypoint import request
    args={**request(),'kaggle_export_start':True}
    monkeypatch.delenv('OWNER_KAGGLE_EXPORT_SENDER_ENABLED',raising=False)
    with pytest.raises(ValueError,match='export_not_configured'):
        adapter._dispatch_owner_kaggle_export_start('owner',args)
    monkeypatch.setenv('OWNER_KAGGLE_EXPORT_SENDER_ENABLED','true')
    monkeypatch.setenv('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED','true')
    monkeypatch.setenv('OWNER_KAGGLE_EXPORT_HF_REPO','example/private')
    monkeypatch.setenv('MODAL_IMAGE_ID','im-12345678')
    monkeypatch.setenv('HF_ARTIFACT_WRITE_TOKEN','test-hf-token')
    monkeypatch.setattr(adapter,'KAGGLE_ACCOUNT','UnjunoOrg')
    monkeypatch.setattr(adapter,'_owner_kaggle_control_secret',lambda *_:'ephemeral')
    monkeypatch.setattr(adapter.modal.Secret,'from_dict',lambda _: 'hf-secret')
    values={}
    def put(key,value,skip_if_exists=False):
        if key in values: return False
        values[key]=value
        return True
    monkeypatch.setattr(adapter,'submission_store',SimpleNamespace(put=put))
    calls=[]
    monkeypatch.setattr(owner_kaggle_export_sandbox,'start_export_sandbox',
        lambda **kw:calls.append(kw) or {'state':'running','sandbox_id':'sb-12345678'})
    with pytest.raises(ValueError): adapter._dispatch_owner_kaggle_export_start('other',args)
    assert values=={} and calls==[]
    first=adapter._dispatch_owner_kaggle_export_start('owner',args)
    second=adapter._dispatch_owner_kaggle_export_start('owner',args)
    assert first['state']=='running' and second['state']=='uncertain' and len(calls)==1
    assert calls[0]['kaggle_secret']=='ephemeral' and calls[0]['hf_secret']=='hf-secret'


def test_export_inspect_recovers_exact_tagged_sender_without_creating(monkeypatch):
    from test_owner_kaggle_export_entrypoint import request
    from owner_kaggle_export_sender import export_sender_identity
    args={**request(),'kaggle_export_inspect':True}
    monkeypatch.setenv('OWNER_KAGGLE_EXPORT_HF_REPO','example/private')
    monkeypatch.setattr(adapter,'KAGGLE_ACCOUNT','UnjunoOrg')
    monkeypatch.setattr(adapter,'submission_store',SimpleNamespace(get=lambda _:None))
    identity=export_sender_identity('owner',args['run_id'],args['plan_fingerprint'],args['export_binding'])
    sandbox=SimpleNamespace(object_id='sb-12345678',get_tags=lambda:identity['tags'],poll=lambda:0)
    lookups=[]
    monkeypatch.setattr(adapter.modal.Sandbox,'from_name',lambda *a,**kw:lookups.append((a,kw)) or sandbox)
    with pytest.raises(ValueError): adapter._dispatch_owner_kaggle_export_inspect('other',args)
    assert lookups==[]
    result=adapter._dispatch_owner_kaggle_export_inspect('owner',args)
    assert result['state']=='stopped' and result['sandbox_id']=='sb-12345678'
    assert result['binding_sha256']==args['export_binding'] and result['cleanup']=='unknown'
    assert len(lookups)==1 and lookups[0][1]['include_terminated'] is True
    sandbox.get_tags=lambda:{'gpu-control-run':'not-the-run'}
    assert adapter._dispatch_owner_kaggle_export_inspect('owner',args)['state']=='uncertain'


def test_export_reconcile_requires_same_private_receipt_and_stopped_sender(monkeypatch):
    from test_owner_kaggle_export_entrypoint import request
    from owner_kaggle_export_sender import export_sender_identity
    args={**request(),'kaggle_export_reconcile':'sb-12345678'}
    monkeypatch.setenv('OWNER_KAGGLE_EXPORT_HF_REPO','example/private')
    monkeypatch.setattr(adapter,'KAGGLE_ACCOUNT','UnjunoOrg')
    monkeypatch.setattr(adapter,'submission_store',SimpleNamespace(get=lambda _:None))
    tags=export_sender_identity('owner',args['run_id'],args['plan_fingerprint'],args['export_binding'])['tags']
    receipt={'service':'huggingface_hub','repo_id':'example/private','repo_type':'model',
        'path_in_repo':f"runs/{args['run_id']}/checkpoint.pt",'revision':'f'*40,'sha256':'d'*64,
        'size_bytes':3,'run_id':args['run_id'],'source_sha':'c'*40,'private':True}
    sandbox=SimpleNamespace(object_id='sb-12345678',get_tags=lambda:tags,poll=lambda:0,
        stdout=[json.dumps({'state':'exported','receipt':receipt})])
    monkeypatch.setattr(adapter.modal.Sandbox,'from_name',lambda *a,**kw:sandbox)
    result=adapter._dispatch_owner_kaggle_export_reconcile('owner',args)
    assert result['state']=='verified' and result['receipt']==receipt
    assert result['cleanup']=='unknown' and result['binding_sha256']==args['export_binding']
    with pytest.raises(ValueError): adapter._dispatch_owner_kaggle_export_reconcile('other',args)


def test_sender_readiness_requires_explicit_release_flags_and_runtime_prerequisites(monkeypatch):
    monkeypatch.setattr(adapter, 'custom_source_volume', object())
    monkeypatch.setattr(adapter, 'modal', SimpleNamespace(
        Sandbox=SimpleNamespace(create=lambda *a,**k:None),
        Image=SimpleNamespace(from_id=lambda *a,**k:None),
        Secret=SimpleNamespace(from_name=lambda *a,**k:None)))
    monkeypatch.setenv('MODAL_IMAGE_ID','im-12345678')
    monkeypatch.setenv('OWNER_KAGGLE_ADMISSION_ENABLED','true')
    monkeypatch.delenv('OWNER_KAGGLE_SENDER_RELEASE_ENABLED',raising=False)
    monkeypatch.setenv('OWNER_KAGGLE_DATASET_SENDER_ENABLED','true')
    monkeypatch.setenv('OWNER_KAGGLE_KERNEL_SENDER_ENABLED','true')
    assert adapter._owner_kaggle_upload_worker_ready() is False
    assert adapter._owner_kaggle_kernel_worker_ready() is False
    monkeypatch.setenv('OWNER_KAGGLE_SENDER_RELEASE_ENABLED','true')
    assert adapter._owner_kaggle_upload_worker_ready() is True
    assert adapter._owner_kaggle_kernel_worker_ready() is True
    monkeypatch.delenv('OWNER_KAGGLE_ADMISSION_ENABLED')
    assert adapter._owner_kaggle_kernel_worker_ready() is False
    monkeypatch.setenv('OWNER_KAGGLE_ADMISSION_ENABLED','true')
    monkeypatch.setenv('OWNER_KAGGLE_KERNEL_SENDER_ENABLED','TRUE')
    assert adapter._owner_kaggle_kernel_worker_ready() is False
    assert adapter._owner_kaggle_upload_worker_ready() is True
    monkeypatch.setenv('MODAL_IMAGE_ID','invalid')
    assert adapter._owner_kaggle_upload_worker_ready() is False
    monkeypatch.setenv('MODAL_IMAGE_ID','im-12345678')
    monkeypatch.setattr(adapter, 'custom_source_volume', None)
    assert adapter._owner_kaggle_upload_worker_ready() is False


def test_readiness_never_certifies_kernel_when_token_preflight_fails(monkeypatch):
    monkeypatch.setenv('OWNER_KAGGLE_ADMISSION_ENABLED', 'true')
    monkeypatch.setenv('OWNER_KAGGLE_OUTPUT_READ_ENABLED', 'true')
    monkeypatch.setattr(adapter, '_owner_kaggle_upload_worker_ready', lambda: True)
    monkeypatch.setattr(adapter, '_owner_kaggle_kernel_worker_ready', lambda: True)
    monkeypatch.setattr(adapter, 'owner_kaggle_readback_worker', object())
    def readback(**args):
        if args['operation'] == 'kernel_token':
            return {'state':'error','reason':'PROVIDER_READBACK_FAILED'}
        return {'state':'ok','remaining_seconds':320,'personal_namespace_verified':True,
                'personal_dataset_scopes_verified':True}
    monkeypatch.setattr(adapter, '_isolated_owner_kaggle_readback', readback)
    state = adapter._dispatch_owner_kaggle_readiness({'owner_kaggle_readiness':{'runtime_seconds':300}})['machine_state']['owner_kaggle_stage']
    assert state['personal_dataset_scopes_verified'] is True
    assert state['personal_kernel_scopes_verified'] is False


def test_ephemeral_readback_injects_only_the_short_lived_kaggle_token(monkeypatch):
    import owner_kaggle_token_guard
    seen=[]
    monkeypatch.setattr(adapter, '_owner_kaggle_token_cache', adapter.EphemeralControlTokenCache())
    monkeypatch.setenv('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED', 'true')
    monkeypatch.setenv('KAGGLE_API_TOKEN', 'root-fixture')
    monkeypatch.setattr(owner_kaggle_token_guard, 'mint_trusted_ephemeral_admin',
        lambda root, account, ttl, **kw: seen.append(('mint', root, account, ttl, kw)) or
        ('child-fixture', int(time.time()) + 900))
    monkeypatch.setattr(adapter.modal.Secret, 'from_dict',
        lambda values: seen.append(('secret', values)) or 'temporary-secret')
    class Worker:
        def with_options(self, **kwargs):
            seen.append(('options', kwargs))
            return self
        def remote(self, **kwargs):
            seen.append(('remote', kwargs))
            return {'state':'ok'}
    monkeypatch.setattr(adapter, 'owner_kaggle_quota_worker', Worker())
    assert adapter._isolated_owner_kaggle_readback(operation='quota', owner='unjunoorg') == {'state':'ok'}
    assert seen[0] == ('mint','root-fixture','unjunoorg',900,{'include_expiration':True})
    assert seen[1] == ('secret',{'KAGGLE_API_TOKEN':'child-fixture'})
    assert seen[2] == ('options',{'secrets':['temporary-secret'],
                                  'env':{'GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN':'true'}})
    assert seen[3] == ('remote',{'operation':'quota','owner':'unjunoorg'})


def test_ephemeral_readiness_requires_both_independent_token_checks(monkeypatch):
    monkeypatch.setenv('OWNER_KAGGLE_ADMISSION_ENABLED', 'true')
    monkeypatch.setenv('OWNER_KAGGLE_OUTPUT_READ_ENABLED', 'true')
    monkeypatch.setenv('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED', 'true')
    monkeypatch.setattr(adapter, '_owner_kaggle_upload_worker_ready', lambda: True)
    monkeypatch.setattr(adapter, '_owner_kaggle_kernel_worker_ready', lambda: True)
    monkeypatch.setattr(adapter, 'owner_kaggle_readback_worker', object())
    for kernel_verified in (False, True):
        def readback(**args):
            if args['operation'] == 'kernel_token':
                return {'state':'ok','personal_kernel_scopes_verified':False,
                        'trusted_ephemeral_admin_verified':kernel_verified}
            return {'state':'ok','remaining_seconds':320,'personal_namespace_verified':True,
                    'personal_dataset_scopes_verified':False,'trusted_ephemeral_admin_verified':True}
        monkeypatch.setattr(adapter, '_isolated_owner_kaggle_readback', readback)
        state = adapter._dispatch_owner_kaggle_readiness(
            {'owner_kaggle_readiness':{'runtime_seconds':300}})['machine_state']['owner_kaggle_stage']
        assert state['credential_mode'] == 'trusted_ephemeral_admin'
        assert state['trusted_ephemeral_admin_verified'] is kernel_verified
        assert state['personal_dataset_scopes_verified'] is False
        assert state['personal_kernel_scopes_verified'] is False


def test_kernel_scope_worker_only_accepts_its_fixed_operation(monkeypatch):
    seen=[]
    monkeypatch.setattr(adapter, '_run_owner_kaggle_readback_worker', lambda **kwargs: seen.append(kwargs) or {'state':'ok'})
    assert adapter._run_owner_kaggle_kernel_scope_worker(operation='kernel_token', owner='example') == {'state':'ok'}
    assert seen == [{'operation':'kernel_token','owner':'example'}]
    with pytest.raises(ValueError):
        adapter._run_owner_kaggle_kernel_scope_worker(operation='kernel', owner='example')
    with pytest.raises(ValueError):
        adapter._run_owner_kaggle_read_only_worker(operation='kernel_token', owner='example')
    with pytest.raises(ValueError):
        adapter._run_owner_kaggle_quota_worker(operation='kernel_token', owner='example')


def test_readiness_handles_unknown_quota_and_rejects_invalid_request(monkeypatch, tmp_path):
    monkeypatch.setattr(adapter, '_linux_readback_ready', lambda: True)
    monkeypatch.setattr(adapter, 'bounded_chunk_scratch', lambda: str(tmp_path))
    monkeypatch.setenv('OWNER_KAGGLE_ADMISSION_ENABLED', 'true')
    monkeypatch.setattr(adapter, '_isolated_owner_kaggle_readback', lambda **_: {'state': 'error'})
    result = adapter._dispatch_owner_kaggle_readiness({'owner_kaggle_readiness': {'runtime_seconds': 300}})
    assert result['machine_state']['owner_kaggle_stage']['quota_remaining_seconds'] is None
    assert result['machine_state']['owner_kaggle_stage']['quota_state'] == 'unknown'
    assert result['machine_state']['owner_kaggle_stage']['free_quota_available'] is False
    assert '確認できません' in result['human_summary']
    for value in (True, 0, 3001, '300'):
        with pytest.raises(ValueError):
            adapter._dispatch_owner_kaggle_readiness({'owner_kaggle_readiness': {'runtime_seconds': value}})


def test_unsigned_readiness_never_invokes_quota(monkeypatch):
    now = int(time.time())
    raw = canonical_json_bytes({'version': 1, 'key_id': 'test-key', 'owner': 'owner',
        'tool': 'experiment_capabilities', 'arguments': {'owner_kaggle_readiness': {'runtime_seconds': 300}},
        'nonce': '6' * 32, 'issued_at': now, 'expires_at': now + 60})
    monkeypatch.setattr(adapter, '_auth_key', lambda: ('test-key', b'x' * 32))
    monkeypatch.setattr(adapter, '_isolated_owner_kaggle_readback', lambda **_: pytest.fail('must not invoke quota'))
    async def receive():
        return {'type': 'http.request', 'body': raw, 'more_body': False}
    request = Request({'type': 'http', 'method': 'POST', 'path': '/internal/sites/v1/tools/experiment_capabilities',
        'headers': [(b'x-gpu-control-sites-signature', ('0' * 64).encode())]}, receive)
    assert asyncio.run(adapter.invoke('experiment_capabilities', request)).status_code == 401


def test_readiness_reports_only_valid_modal_runtime_image_id(monkeypatch):
    monkeypatch.delenv('OWNER_KAGGLE_ADMISSION_ENABLED', raising=False)
    monkeypatch.setenv('MODAL_IMAGE_ID', 'im-Running12345')
    result = adapter._dispatch_owner_kaggle_readiness({'owner_kaggle_readiness': {'runtime_seconds': 300}})
    assert result['machine_state']['owner_kaggle_stage']['stage_image_digest'] == 'im-Running12345'
    monkeypatch.setenv('MODAL_IMAGE_ID', 'malformed')
    result = adapter._dispatch_owner_kaggle_readiness({'owner_kaggle_readiness': {'runtime_seconds': 300}})
    assert result['machine_state']['owner_kaggle_stage']['stage_image_digest'] is None


def test_dataset_recovery_receipt_requires_owner_plan_and_exact_dataset():
    from owner_kaggle_adapter_readback import validate_kaggle_dataset_recovery_request
    args = request_args()
    receipt = {'owner': 'owner', 'run_id': args['run_id'], 'fingerprint': args['plan_fingerprint'],
        'commit': args['approved_plan']['commit'], 'account': 'unjunoorg',
        'dataset_id': 'unjunoorg/gc-source-' + args['run_id'],
        'source_sha256': 'd' * 64, 'wheelhouse_sha256': 'e' * 64}
    args = {key: value for key, value in args.items() if key in ('run_id', 'plan_fingerprint', 'approved_plan')}
    args['kaggle_dataset_receipt'] = receipt
    assert validate_kaggle_dataset_recovery_request('owner', args, account='unjunoorg')['operation'] == 'dataset_discover'
    with pytest.raises(ValueError):
        validate_kaggle_dataset_recovery_request('other', args, account='unjunoorg')
    receipt['dataset_id'] = 'unjunoorg/other'
    with pytest.raises(ValueError):
        validate_kaggle_dataset_recovery_request('owner', args, account='unjunoorg')


def test_dataset_send_ticket_is_owner_bound_short_lived_and_single_use(monkeypatch):
    args = request_args()
    run, fingerprint, plan = args['run_id'], args['plan_fingerprint'], args['approved_plan']
    descriptor = {'resource': 'unjunoorg/gc-source-' + run, 'source_sha256': 'd' * 64, 'wheelhouse_sha256': 'e' * 64}
    digest = hashlib.sha256(canonical_json_bytes({'owner': 'owner', 'run_id': run, 'fingerprint': fingerprint,
        'operation': 'kaggle_dataset_create', 'dataset_version': None, 'descriptor': descriptor})).hexdigest()
    now = int(time.time())
    ticket = {'owner': 'owner', 'run_id': run, 'fingerprint': fingerprint, 'binding_sha256': digest,
        'dataset_id': descriptor['resource'], 'source_sha256': descriptor['source_sha256'],
        'wheelhouse_sha256': descriptor['wheelhouse_sha256'], 'issued_at': now, 'expires_at': now + 30}
    args = {'run_id': run, 'plan_fingerprint': fingerprint, 'approved_plan': plan, 'kaggle_dataset_send_ticket': ticket}
    items = {}
    class Store:
        def put(self, key, value, skip_if_exists):
            assert skip_if_exists
            if key in items: return False
            items[key] = value
            return True
        def get(self, key): return items.get(key)
    monkeypatch.setattr(adapter, 'submission_store', Store())
    with pytest.raises(ValueError): adapter._dispatch_owner_kaggle_dataset_ticket('other', args)
    expired = dict(ticket, expires_at=now - 1)
    with pytest.raises(ValueError): adapter._dispatch_owner_kaggle_dataset_ticket('owner', {**args, 'kaggle_dataset_send_ticket': expired})
    modified = dict(ticket, source_sha256='f' * 64)
    with pytest.raises(ValueError): adapter._dispatch_owner_kaggle_dataset_ticket('owner', {**args, 'kaggle_dataset_send_ticket': modified})
    assert not items
    rejected=adapter._dispatch_owner_kaggle_dataset_ticket('owner', args)
    assert rejected == {'state':'precreate_blocked','owner':'owner','run_id':run,'fingerprint':fingerprint,
        'operation':'kaggle_dataset_create','binding_sha256':digest}
    assert adapter._dispatch_owner_kaggle_dataset_ticket('owner', args) == rejected


def test_signed_dataset_ticket_route_blocks_nonce_and_new_nonce_replay(monkeypatch):
    args0 = request_args()
    run, fp, plan = args0['run_id'], args0['plan_fingerprint'], args0['approved_plan']
    desc = {'resource': 'unjunoorg/gc-source-' + run, 'source_sha256': 'd' * 64, 'wheelhouse_sha256': 'e' * 64}
    digest = hashlib.sha256(canonical_json_bytes({'owner': 'owner', 'run_id': run, 'fingerprint': fp,
        'operation': 'kaggle_dataset_create', 'dataset_version': None, 'descriptor': desc})).hexdigest()
    now, key = int(time.time()), b'x' * 32
    ticket = {'owner': 'owner', 'run_id': run, 'fingerprint': fp, 'binding_sha256': digest,
        'dataset_id': desc['resource'], 'source_sha256': desc['source_sha256'],
        'wheelhouse_sha256': desc['wheelhouse_sha256'], 'issued_at': now, 'expires_at': now + 30}
    args = {'run_id': run, 'plan_fingerprint': fp, 'approved_plan': plan, 'kaggle_dataset_send_ticket': ticket}
    class Store:
        def __init__(self): self.items = {}
        def put(self, key, value, skip_if_exists=True):
            if key in self.items: return False
            self.items[key] = value
            return True
        def get(self, key): return self.items.get(key)
    monkeypatch.setattr(adapter, '_auth_key', lambda: ('test-key', key))
    monkeypatch.setattr(adapter, 'nonce_store', Store())
    monkeypatch.setattr(adapter, 'submission_store', Store())
    monkeypatch.setattr(adapter, '_dispatch_custom_training', lambda *a, **k: pytest.fail('must not launch'))
    def invoke(nonce):
        payload = {'version': 1, 'key_id': 'test-key', 'owner': 'owner', 'tool': 'training_submit',
            'arguments': args, 'nonce': nonce, 'issued_at': now, 'expires_at': now + 60}
        raw = canonical_json_bytes(payload)
        signature = hmac.new(key, raw, hashlib.sha256).hexdigest()
        async def receive(): return {'type': 'http.request', 'body': raw, 'more_body': False}
        request = Request({'type': 'http', 'method': 'POST', 'path': '/internal/sites/v1/tools/training_submit',
            'headers': [(b'x-gpu-control-sites-signature', signature.encode())]}, receive)
        return asyncio.run(adapter.invoke('training_submit', request))
    assert invoke('3' * 32)['state'] == 'precreate_blocked'
    assert getattr(invoke('3' * 32), 'status_code', None) in (400, 403, 409)
    assert invoke('4' * 32)['state'] == 'precreate_blocked'


def test_large_input_stage_rechecks_verifier_at_dispatch_after_preflight(monkeypatch):
    import owner_kaggle_stage_lifecycle as lifecycle
    args={'run_id':'a'*32,'plan':{'provider':'kaggle','dataset_verification_runtime_seconds':300}}
    monkeypatch.setattr(adapter,'submission_store',SimpleNamespace(get=lambda *_:None))
    monkeypatch.setattr(adapter,'_owner_kaggle_upload_worker_ready',lambda:True)
    monkeypatch.setattr(adapter,'_owner_kaggle_kernel_worker_ready',lambda:True)
    monkeypatch.setattr(adapter,'_owner_kaggle_sender_configured',lambda _flag:False)
    monkeypatch.setattr(adapter,'owner_kaggle_readback_worker',object())
    monkeypatch.setenv('OWNER_KAGGLE_OUTPUT_READ_ENABLED','true')
    monkeypatch.setattr(lifecycle,'dispatch_owner_kaggle_stage',lambda *a,**k:pytest.fail('must not create a stage'))
    monkeypatch.setattr(lifecycle,'reject_owner_kaggle_stage_image',lambda *a,**k:{'state':'blocked','reason':k['reason']})
    assert adapter._dispatch_custom_training('owner','training_submit',args,holder_id=None) == {
        'state':'blocked','reason':'OWNER_KAGGLE_PIPELINE_NOT_READY'}
    monkeypatch.setattr(adapter,'_owner_kaggle_sender_configured',lambda _flag:True)
    monkeypatch.setattr(adapter.modal.Secret,'from_name',lambda *a,**k:SimpleNamespace(
        hydrate=lambda:(_ for _ in ()).throw(RuntimeError('missing required key'))))
    assert adapter._dispatch_custom_training('owner','training_submit',args,holder_id=None) == {
        'state':'blocked','reason':'OWNER_KAGGLE_PIPELINE_NOT_READY'}


def test_verifier_readiness_hydrates_only_the_exact_read_secret_and_fails_closed(monkeypatch):
    calls=[]
    monkeypatch.setattr(adapter,'_owner_kaggle_sender_configured',lambda flag:flag=='OWNER_KAGGLE_VERIFY_SENDER_ENABLED')
    class Secret:
        def hydrate(self): calls.append('hydrate')
    monkeypatch.setattr(adapter.modal.Secret,'from_name',lambda name,**kwargs:calls.append((name,kwargs)) or Secret())
    assert adapter._owner_kaggle_verifier_worker_ready() is True
    assert calls == [('gpu-control-kaggle-read-only',{'required_keys':['KAGGLE_API_TOKEN']}),'hydrate']
    monkeypatch.setattr(Secret,'hydrate',lambda self:(_ for _ in ()).throw(RuntimeError('private provider error')))
    assert adapter._owner_kaggle_verifier_worker_ready() is False


def test_verifier_ephemeral_mode_still_requires_sender_configuration(monkeypatch):
    monkeypatch.setenv('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED', 'true')
    monkeypatch.setattr(adapter, '_owner_kaggle_sender_configured', lambda _flag: False)
    assert adapter._owner_kaggle_verifier_worker_ready() is False
    monkeypatch.setattr(adapter, '_owner_kaggle_sender_configured', lambda _flag: True)
    assert adapter._owner_kaggle_verifier_worker_ready() is True


def test_ticket_launch_path_uses_only_dedicated_secret_and_exact_image(monkeypatch):
    import custom_training_sandbox
    args0 = request_args()
    run, fp, plan = args0['run_id'], args0['plan_fingerprint'], args0['approved_plan']
    plan.update(image_digest='im-12345678', dataset_upload_runtime_seconds=60,
                paid_fallback_allowed=False, provider_max_cost_microusd=0)
    desc = {'resource': 'unjunoorg/gc-source-' + run, 'source_sha256': 'd' * 64, 'wheelhouse_sha256': 'e' * 64}
    digest = hashlib.sha256(canonical_json_bytes({'owner': 'owner', 'run_id': run, 'fingerprint': fp,
        'operation': 'kaggle_dataset_create', 'dataset_version': None, 'descriptor': desc})).hexdigest()
    now = int(time.time())
    ticket = {'owner': 'owner', 'run_id': run, 'fingerprint': fp, 'binding_sha256': digest,
        'dataset_id': desc['resource'], 'source_sha256': desc['source_sha256'],
        'wheelhouse_sha256': desc['wheelhouse_sha256'], 'issued_at': now, 'expires_at': now + 30}
    args = {'run_id': run, 'plan_fingerprint': fp, 'approved_plan': plan, 'kaggle_dataset_send_ticket': ticket}
    seen = []
    monkeypatch.setattr(adapter, 'submission_store', type('Store', (), {'put': lambda *a, **kw: True})())
    monkeypatch.setattr(adapter, '_owner_kaggle_upload_worker_ready', lambda: True)
    monkeypatch.setenv('MODAL_IMAGE_ID', 'im-12345678')
    monkeypatch.setattr(adapter.modal.Secret, 'from_name', lambda name, **kw: seen.append((name, kw)) or 'dedicated')
    monkeypatch.setattr(adapter.modal.Image, 'from_id', lambda image_id: image_id)
    monkeypatch.setattr(custom_training_sandbox, 'create_owner_kaggle_upload_sandbox',
        lambda *a, **kw: seen.append(kw))
    assert adapter._dispatch_owner_kaggle_dataset_ticket('owner', args) == {'state': 'uncertain'}
    assert seen[0] == ('gpu-control-kaggle-dataset-only', {'required_keys': ['KAGGLE_API_TOKEN']})
    assert seen[1]['kaggle_secret'] == 'dedicated' and seen[1]['image'] == plan['image_digest']
    assert 'adapter_auth_secret' not in seen[1] and 'provider_secret' not in seen[1]


@pytest.mark.parametrize('mint_ok', [False, True])
def test_dataset_ticket_uses_ephemeral_secret_or_fences_before_creation(monkeypatch, mint_ok):
    import custom_training_sandbox
    import owner_kaggle_token_guard
    args0=request_args()
    run,fp,plan=args0['run_id'],args0['plan_fingerprint'],args0['approved_plan']
    plan.update(image_digest='im-12345678',dataset_upload_runtime_seconds=60,
                paid_fallback_allowed=False,provider_max_cost_microusd=0)
    desc={'resource':'unjunoorg/gc-source-'+run,'source_sha256':'d'*64,'wheelhouse_sha256':'e'*64}
    digest=hashlib.sha256(canonical_json_bytes({'owner':'owner','run_id':run,'fingerprint':fp,
        'operation':'kaggle_dataset_create','dataset_version':None,'descriptor':desc})).hexdigest()
    now=int(time.time())
    ticket={'owner':'owner','run_id':run,'fingerprint':fp,'binding_sha256':digest,
        'dataset_id':desc['resource'],'source_sha256':desc['source_sha256'],
        'wheelhouse_sha256':desc['wheelhouse_sha256'],'issued_at':now,'expires_at':now+30}
    seen=[]
    monkeypatch.setattr(adapter, '_owner_kaggle_token_cache', adapter.EphemeralControlTokenCache())
    monkeypatch.setenv('OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED','true')
    monkeypatch.setenv('KAGGLE_API_TOKEN','root-fixture')
    monkeypatch.setenv('MODAL_IMAGE_ID','im-12345678')
    monkeypatch.setattr(adapter,'submission_store',type('Store',(),{'put':lambda *a,**k:True})())
    monkeypatch.setattr(adapter,'_owner_kaggle_upload_worker_ready',lambda:True)
    monkeypatch.setattr(adapter.modal.Image,'from_id',lambda _:'fixed-image')
    def mint(root,account,ttl,**kw):
        assert (root,account,ttl,kw)==('root-fixture','unjunoorg',900,{'include_expiration':True})
        if not mint_ok: raise ValueError('sensitive detail')
        return 'child-fixture',int(time.time())+900
    monkeypatch.setattr(owner_kaggle_token_guard,'mint_trusted_ephemeral_admin',mint)
    monkeypatch.setattr(adapter.modal.Secret,'from_dict',lambda values:seen.append(('secret',values)) or 'ephemeral')
    monkeypatch.setattr(custom_training_sandbox,'create_owner_kaggle_upload_sandbox',
                        lambda *a,**kw:seen.append(('sandbox',kw)))
    result=adapter._dispatch_owner_kaggle_dataset_ticket('owner',{'run_id':run,'plan_fingerprint':fp,
        'approved_plan':plan,'kaggle_dataset_send_ticket':ticket})
    if mint_ok:
        assert result=={'state':'uncertain'}
        assert seen[0]==('secret',{'KAGGLE_API_TOKEN':'child-fixture'})
        assert seen[1][1]['kaggle_secret']=='ephemeral' and seen[1][1]['ephemeral_admin'] is True
        assert 'root-fixture' not in repr(seen[1])
    else:
        assert result['state']=='precreate_blocked' and seen==[]
        assert 'sensitive detail' not in repr(result)


def test_verify_ticket_is_owner_bound_one_shot_and_uses_read_only_secret(monkeypatch):
    import custom_training_sandbox
    args0=request_args()
    run,fp,plan=args0['run_id'],args0['plan_fingerprint'],args0['approved_plan']
    plan.update(image_digest='im-12345678',dataset_verification_runtime_seconds=300,
        dataset_source_wheel_bytes_limit=1024**3,staging_runtime_seconds=600,
        dataset_upload_runtime_seconds=60,kernel_push_runtime_seconds=60,staging_hourly_microusd=100,
        estimated_total_sandbox_cost_microusd=32,max_cost_microusd=100,staging_max_cost_microusd=100,
        paid_fallback_allowed=False,provider_max_cost_microusd=0)
    desc={'resource':'unjunoorg/gc-source-'+run,'source_sha256':'d'*64,'wheelhouse_sha256':'e'*64}
    digest=hashlib.sha256(canonical_json_bytes({'owner':'owner','run_id':run,'fingerprint':fp,
        'operation':'kaggle_dataset_create','dataset_version':None,'descriptor':desc})).hexdigest()
    now=int(time.time())
    ticket={'owner':'owner','run_id':run,'fingerprint':fp,'binding_sha256':digest,
        'dataset_id':desc['resource'],'dataset_version':1,'source_sha256':desc['source_sha256'],
        'wheelhouse_sha256':desc['wheelhouse_sha256'],'issued_at':now,'expires_at':now+30}
    args={'run_id':run,'plan_fingerprint':fp,'approved_plan':plan,'kaggle_verify_ticket':ticket}
    records={};seen=[]
    class Store:
        def put(self,key,value,skip_if_exists):
            if key in records:return False
            records[key]=value;return True
        def get(self,key):return records.get(key)
    monkeypatch.setattr(adapter,'submission_store',Store())
    monkeypatch.setattr(adapter,'_owner_kaggle_sender_configured',lambda flag: flag=='OWNER_KAGGLE_VERIFY_SENDER_ENABLED')
    monkeypatch.setenv('MODAL_IMAGE_ID','im-12345678')
    monkeypatch.setattr(adapter.modal.Image,'from_id',lambda image_id:image_id)
    monkeypatch.setattr(adapter.modal.Secret,'from_name',lambda name,**kwargs:seen.append((name,kwargs)) or 'read-secret')
    monkeypatch.setattr(custom_training_sandbox,'create_owner_kaggle_verify_sandbox',
        lambda *a,**kwargs:seen.append(kwargs) or SimpleNamespace(object_id='sb-12345678'))
    with pytest.raises(ValueError):adapter._dispatch_owner_kaggle_verify_ticket('other',args)
    with pytest.raises(ValueError):adapter._dispatch_owner_kaggle_verify_ticket('owner',
        {**args,'kaggle_verify_ticket':{**ticket,'source_sha256':'f'*64}})
    assert records == {}
    assert adapter._dispatch_owner_kaggle_verify_ticket('owner',args) == {'state':'uncertain','sandbox_id':'sb-12345678'}
    assert seen[0] == ('gpu-control-kaggle-read-only',{'required_keys':['KAGGLE_API_TOKEN']})
    assert seen[1]['kaggle_read_secret'] == 'read-secret' and seen[1]['image'] == plan['image_digest']
    with pytest.raises(ValueError,match='kaggle_ticket_already_consumed'):
        adapter._dispatch_owner_kaggle_verify_ticket('owner',args)
    assert len([item for item in seen if isinstance(item,dict)]) == 1
    receipt={key:value for key,value in ticket.items() if key not in {'issued_at','expires_at'}}
    status_args={'run_id':run,'plan_fingerprint':fp,'approved_plan':plan,'kaggle_verify_receipt':receipt}
    result={'state':'verified','run_id':run,'dataset_id':desc['resource'],'version':1,
        'source_sha256':desc['source_sha256'],'wheelhouse_sha256':desc['wheelhouse_sha256'],'binding_sha256':digest}
    tags={'gpu-control-run':run,'gpu-control-operation':'kaggle_dataset_verify','gpu-control-binding':digest}
    sandbox=SimpleNamespace(object_id='sb-12345678',get_tags=lambda:tags,poll=lambda:0,
                            stdout=[json.dumps(result)])
    monkeypatch.setattr(adapter.modal.Sandbox,'from_name',lambda *a,**kw:sandbox)
    observed=adapter._inspect_owner_kaggle_verify_sandbox('owner',status_args)
    assert observed['state']=='verified' and observed['sandbox_state']=='stopped'
    assert observed['cleanup']=='unknown'
    records.clear()  # Expired adapter state permits only read-only recovery.
    assert adapter._inspect_owner_kaggle_verify_sandbox('owner',status_args)['state']=='verified'
    records['owner-kaggle-verify-ticket:'+run]={'owner':'owner','fingerprint':fp,'binding_sha256':digest,'state':'precreate_blocked'}
    blocked=adapter._inspect_owner_kaggle_verify_sandbox('owner',status_args)
    assert blocked['state']=='precreate_blocked' and blocked['operation']=='kaggle_dataset_verify'
    records.clear()
    sandbox.stdout=[json.dumps({**result,'version':True})]
    assert adapter._inspect_owner_kaggle_verify_sandbox('owner',status_args)['state']=='stopped_unverified'
    sandbox.stdout=[json.dumps({**result,'source_sha256':'f'*64})]
    assert adapter._inspect_owner_kaggle_verify_sandbox('owner',status_args)['state']=='stopped_unverified'
    sandbox.poll=lambda:1
    stopped=adapter._inspect_owner_kaggle_verify_sandbox('owner',status_args)
    assert stopped == {'state':'stopped_unverified','sandbox_id':'sb-12345678',
                       'binding_sha256':digest,'cleanup':'unknown'}
    sandbox.poll=lambda:None
    assert adapter._inspect_owner_kaggle_verify_sandbox('owner',status_args)['state']=='running'
    tags['gpu-control-binding']='f'*64
    assert adapter._inspect_owner_kaggle_verify_sandbox('owner',status_args)['state']=='unknown'
    with pytest.raises(ValueError):adapter._inspect_owner_kaggle_verify_sandbox('other',status_args)


def test_training_environment_passes_explicit_sender_flags_without_credentials(monkeypatch):
    flags=('OWNER_KAGGLE_SENDER_RELEASE_ENABLED','OWNER_KAGGLE_DATASET_SENDER_ENABLED',
           'OWNER_KAGGLE_KERNEL_SENDER_ENABLED','OWNER_KAGGLE_VERIFY_SENDER_ENABLED',
           'OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED')
    for flag in flags:monkeypatch.setenv(flag,'true')
    monkeypatch.setenv('KAGGLE_API_TOKEN','sensitive-fixture')
    result=adapter._training_environment()
    assert result['OWNER_KAGGLE_SENDER_RELEASE_ENABLED']=='true'
    assert result['OWNER_KAGGLE_VERIFY_SENDER_ENABLED']=='true'
    assert result['OWNER_KAGGLE_DATASET_SENDER_ENABLED']=='true'
    assert result['OWNER_KAGGLE_KERNEL_SENDER_ENABLED']=='true'
    assert result['OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED']=='true'
    assert 'KAGGLE_API_TOKEN' not in result
    for flag in flags: monkeypatch.delenv(flag)
    assert not any(flag in adapter._training_environment() for flag in flags)


def test_training_environment_passes_only_explicit_runpod_and_hf_configuration(monkeypatch):
    values={'OWNER_RUNPOD_SOURCE_STAGE_ENABLED':'true','OWNER_HF_QUOTA_READ_ENABLED':'true','OWNER_HF_SEPARATE_SECRET_ENABLED':'true',
            'OWNER_HF_EXPECTED_ACCOUNT':'Unjuno'}
    for name,value in values.items(): monkeypatch.setenv(name,value)
    monkeypatch.setenv('HF_TOKEN','sensitive-fixture')
    for worker in (False,True):
        actual=adapter._training_environment(training_worker=worker)
        for name,value in values.items():
            if name=='OWNER_RUNPOD_SOURCE_STAGE_ENABLED' and not worker:
                assert name not in actual
            else:
                assert actual[name]==value
        assert 'HF_TOKEN' not in actual
    for name in values: monkeypatch.delenv(name)
    for worker in (False,True):
        assert not set(values).intersection(adapter._training_environment(training_worker=worker))


def test_kernel_ticket_binding_is_single_use_and_cannot_launch_when_not_ready(monkeypatch):
    args = request_args()
    run, fp, plan = args['run_id'], args['plan_fingerprint'], args['approved_plan']
    desc = {'resource': 'unjunoorg/gc-run-' + run, 'dataset_id': 'unjunoorg/gc-source-' + run,
            'dataset_version': 1, 'runner_sha256': 'e' * 64}
    digest = hashlib.sha256(canonical_json_bytes({'owner': 'owner', 'run_id': run, 'fingerprint': fp,
        'operation': 'kaggle_kernel_push', 'dataset_version': 1, 'descriptor': desc})).hexdigest()
    now = int(time.time())
    ticket = {'owner': 'owner', 'run_id': run, 'fingerprint': fp, 'binding_sha256': digest,
        'dataset_id': desc['dataset_id'], 'dataset_version': 1, 'kernel_id': desc['resource'],
        'runner_sha256': desc['runner_sha256'], 'issued_at': now, 'expires_at': now + 30}
    args = {'run_id': run, 'plan_fingerprint': fp, 'approved_plan': plan, 'kaggle_kernel_send_ticket': ticket}
    items = {}
    class Store:
        def put(self, key, value, skip_if_exists):
            if key in items: return False
            items[key] = value; return True
        def get(self, key): return items.get(key)
    monkeypatch.setattr(adapter, 'submission_store', Store())
    with pytest.raises(ValueError): adapter._dispatch_owner_kaggle_kernel_ticket('other', args)
    with pytest.raises(ValueError): adapter._dispatch_owner_kaggle_kernel_ticket('owner',
        {**args, 'kaggle_kernel_send_ticket': {**ticket, 'runner_sha256': 'f' * 64}})
    with pytest.raises(ValueError): adapter._dispatch_owner_kaggle_kernel_ticket('owner',
        {**args, 'kaggle_kernel_send_ticket': {**ticket, 'expires_at': now - 1}})
    assert not items
    rejected=adapter._dispatch_owner_kaggle_kernel_ticket('owner', args)
    assert rejected == {'state':'precreate_blocked','owner':'owner','run_id':run,'fingerprint':fp,
        'operation':'kaggle_kernel_push','binding_sha256':digest}
    assert adapter._dispatch_owner_kaggle_kernel_ticket('owner', args) == rejected


def test_precreate_tombstone_fences_a_competing_sender(monkeypatch):
    items = {}
    class Store:
        def put(self, key, value, skip_if_exists):
            if key in items: return False
            items[key]=value; return True
        def get(self, key): return items.get(key)
    monkeypatch.setattr(adapter,'submission_store',Store())
    ticket={'run_id':'a'*32,'fingerprint':'b'*64,'binding_sha256':'c'*64}
    proof=adapter._claim_owner_kaggle_ticket('owner',ticket,'kaggle_dataset_create',False)
    assert proof['state']=='precreate_blocked'
    with pytest.raises(ValueError,match='kaggle_ticket_already_consumed'):
        adapter._claim_owner_kaggle_ticket('owner',ticket,'kaggle_dataset_create',True)
    items.clear()
    assert adapter._claim_owner_kaggle_ticket('owner',ticket,'kaggle_dataset_create',True) is None
    with pytest.raises(ValueError,match='kaggle_ticket_already_consumed'):
        adapter._claim_owner_kaggle_ticket('owner',ticket,'kaggle_dataset_create',False)


@pytest.mark.parametrize('failure', ['image_mismatch','secret_unavailable'])
def test_sender_precreate_prerequisite_failure_records_tombstone(monkeypatch, failure):
    args0=request_args();run,fp,plan=args0['run_id'],args0['plan_fingerprint'],args0['approved_plan']
    plan.update(image_digest='im-12345678')
    desc={'resource':'unjunoorg/gc-source-'+run,'source_sha256':'d'*64,'wheelhouse_sha256':'e'*64}
    digest=hashlib.sha256(canonical_json_bytes({'owner':'owner','run_id':run,'fingerprint':fp,
        'operation':'kaggle_dataset_create','dataset_version':None,'descriptor':desc})).hexdigest()
    now=int(time.time());ticket={'owner':'owner','run_id':run,'fingerprint':fp,'binding_sha256':digest,
        'dataset_id':desc['resource'],'source_sha256':desc['source_sha256'],
        'wheelhouse_sha256':desc['wheelhouse_sha256'],'issued_at':now,'expires_at':now+30}
    items={}
    class Store:
        def put(self,key,value,skip_if_exists):
            if key in items:return False
            items[key]=value;return True
        def get(self,key):return items.get(key)
    monkeypatch.setattr(adapter,'submission_store',Store())
    monkeypatch.setattr(adapter,'_owner_kaggle_upload_worker_ready',lambda:True)
    monkeypatch.setenv('MODAL_IMAGE_ID','im-Different123' if failure=='image_mismatch' else 'im-12345678')
    monkeypatch.setattr(adapter.modal.Image,'from_id',lambda _id:'image')
    def secret(*_args,**_kwargs):raise RuntimeError('private details')
    monkeypatch.setattr(adapter.modal.Secret,'from_name',secret)
    result=adapter._dispatch_owner_kaggle_dataset_ticket('owner',{'run_id':run,'plan_fingerprint':fp,
        'approved_plan':plan,'kaggle_dataset_send_ticket':ticket})
    assert result['state']=='precreate_blocked' and result['binding_sha256']==digest
    assert list(items.values())[0]['state']=='precreate_blocked'
    assert 'private details' not in json.dumps(result)


def test_control_sandbox_lookup_checks_bound_tags_and_never_treats_missing_as_stopped(monkeypatch):
    args0 = request_args()
    run, fp, plan = args0['run_id'], args0['plan_fingerprint'], args0['approved_plan']
    # The existing stage identity validator requires these owner-plan fields.
    plan.update(provider_resource_id='gpu-control-provider-adapter/owner_kaggle_stage', gpu_count=1,
        provider_max_cost_microusd=0, paid_fallback_allowed=False, staging_max_cost_microusd=100,
        max_cost_microusd=100, repository='owner/repo', runtime_seconds=60,
        manifest_sha256='f'*64, lock_sha256='e'*64, dependencies_lock='requirements.lock', command=['python','train.py'])
    receipt={'owner':'owner','run_id':run,'fingerprint':fp,'operation':'kaggle_dataset_create','binding_sha256':'d'*64}
    args={'run_id':run,'plan_fingerprint':fp,'approved_plan':plan,'kaggle_sandbox_receipt':receipt}
    monkeypatch.setattr(adapter,'KAGGLE_ACCOUNT','unjunoorg')
    monkeypatch.setattr(adapter,'submission_store',SimpleNamespace(get=lambda _key:None))
    class Sandbox:
        object_id='sb-Abcdefgh1234'
        def get_tags(self): return {'gpu-control-run':run,'gpu-control-operation':receipt['operation'],'gpu-control-binding':receipt['binding_sha256']}
        def poll(self): return 0
    calls=[]
    monkeypatch.setattr(adapter.modal.Sandbox,'from_name',lambda app,name,**kwargs: calls.append((app,name,kwargs)) or Sandbox())
    marker={'owner':'owner','fingerprint':fp,'binding_sha256':receipt['binding_sha256'],'state':'precreate_blocked'}
    monkeypatch.setattr(adapter,'submission_store',SimpleNamespace(get=lambda _key:marker))
    assert adapter._dispatch_owner_kaggle_sandbox_status('owner',args)=={
        'state':'precreate_blocked',**receipt}
    assert calls == []
    monkeypatch.setattr(adapter,'submission_store',SimpleNamespace(get=lambda _key:None))
    assert adapter._dispatch_owner_kaggle_sandbox_status('owner',args)=={'state':'stopped','sandbox_id':'sb-Abcdefgh1234'}
    assert calls[0][1]=='owner-kaggle-upload-'+run and calls[0][2]['include_terminated'] is True
    assert calls[0][2]['environment_name'] == 'main'
    monkeypatch.setattr(Sandbox,'get_tags',lambda self: {})
    assert adapter._dispatch_owner_kaggle_sandbox_status('owner',args)=={'state':'unknown'}
    monkeypatch.setattr(adapter.modal.Sandbox,'from_name',lambda *a,**k: (_ for _ in ()).throw(RuntimeError('not found')))
    assert adapter._dispatch_owner_kaggle_sandbox_status('owner',args)=={'state':'unknown'}
