import asyncio
import time
from types import SimpleNamespace

import pytest
from starlette.requests import Request

import provider_adapter as adapter
from canonical_json import canonical_json_bytes


def owner_api(monkeypatch, quota_callback, name="Unjuno"):
    import huggingface_hub
    monkeypatch.setenv('OWNER_HF_SEPARATE_SECRET_ENABLED', 'true')
    monkeypatch.setenv('HF_TOKEN', 'owner-fixture')
    api = SimpleNamespace(whoami=lambda **_: {"type": "user", "name": name},
                          get_zero_gpu_quota=lambda **_: quota_callback())
    monkeypatch.setattr(huggingface_hub, 'HfApi', lambda **_: api)


@pytest.mark.parametrize("flag", ["", "false", "invalid"])
def test_no_registered_workload_fallback(monkeypatch, flag):
    import huggingface_hub
    monkeypatch.setenv('OWNER_HF_QUOTA_READ_ENABLED', 'true')
    monkeypatch.setenv('OWNER_HF_EXPECTED_ACCOUNT', 'Unjuno')
    monkeypatch.setenv('OWNER_HF_SEPARATE_SECRET_ENABLED', flag)
    monkeypatch.setenv('HF_TOKEN', 'ambient-fixture')
    monkeypatch.setattr(adapter, '_service', lambda: pytest.fail('legacy credential'))
    monkeypatch.setattr(huggingface_hub, 'HfApi', lambda **_: pytest.fail('ambient credential'))
    result = adapter._dispatch_owner_hf_readiness({'owner_hf_readiness': {'runtime_seconds': 30}})
    state = result['machine_state']['owner_hf_readiness']
    assert state['quota_state'] == 'unknown' and not state['configured_account_match']


def test_readiness_defaults_off_and_never_claims_execution(monkeypatch):
    monkeypatch.delenv('OWNER_HF_QUOTA_READ_ENABLED', raising=False)
    monkeypatch.setattr(adapter, '_service', lambda: pytest.fail('must not read quota'))
    state = adapter._dispatch_owner_hf_readiness({'owner_hf_readiness': {'runtime_seconds': 30}})['machine_state']['owner_hf_readiness']
    assert state == {'quota_state': 'unknown', 'quota_observation_only': True, 'provider_cost_cap_verified': False,
                     'configured_account_match': False, 'isolation_verified': False, 'execution_available': False}


@pytest.mark.parametrize(('remaining','used','expected'), [
    (60, 0, 'sufficient'), (29, 0, 'insufficient'), (60, 1, 'unsafe'),
    (float('nan'), 0, 'unknown'), (60, None, 'unknown'), (True, 0, 'unknown'),
])
def test_readiness_validates_provider_snapshot(monkeypatch, remaining, used, expected):
    monkeypatch.setenv('OWNER_HF_QUOTA_READ_ENABLED', 'true')
    monkeypatch.setenv('OWNER_HF_EXPECTED_ACCOUNT', 'Unjuno')
    quota = SimpleNamespace(remaining=remaining, overquota_used=used)
    owner_api(monkeypatch, lambda: quota)
    state = adapter._dispatch_owner_hf_readiness({'owner_hf_readiness': {'runtime_seconds': 30}})['machine_state']['owner_hf_readiness']
    assert state['quota_state'] == expected
    assert state['execution_available'] is False
    assert state['provider_cost_cap_verified'] is False


def test_mismatched_account_never_reads_quota(monkeypatch):
    monkeypatch.setenv('OWNER_HF_QUOTA_READ_ENABLED', 'true')
    monkeypatch.setenv('OWNER_HF_EXPECTED_ACCOUNT', 'Unjuno')
    owner_api(monkeypatch, lambda: pytest.fail('wrong account must not be queried'), name='unjunoa')
    state = adapter._dispatch_owner_hf_readiness({'owner_hf_readiness': {'runtime_seconds': 30}})['machine_state']['owner_hf_readiness']
    assert state['quota_state'] == 'unknown'
    assert state['configured_account_match'] is False


def test_separate_owner_space_credential_is_used_only_for_readiness(monkeypatch):
    import huggingface_hub
    token='owner-private-fixture'
    monkeypatch.setenv('OWNER_HF_QUOTA_READ_ENABLED','true')
    monkeypatch.setenv('OWNER_HF_SEPARATE_SECRET_ENABLED','true')
    monkeypatch.setenv('OWNER_HF_EXPECTED_ACCOUNT','Unjuno')
    monkeypatch.setenv('HF_TOKEN',token)
    monkeypatch.setattr(adapter,'_service',lambda:pytest.fail('legacy backend must not be used'))
    calls=[]
    class Api:
        def __init__(self,*,token): calls.append(('create',token))
        def whoami(self,*,token): calls.append(('whoami',token));return {'type':'user','name':'Unjuno'}
        def get_zero_gpu_quota(self,*,token): calls.append(('quota',token));return SimpleNamespace(remaining=300,overquota_used=0)
    monkeypatch.setattr(huggingface_hub,'HfApi',Api)
    result=adapter._dispatch_owner_hf_readiness({'owner_hf_readiness':{'runtime_seconds':30}})
    state=result['machine_state']['owner_hf_readiness']
    assert state['quota_state']=='sufficient' and state['configured_account_match'] is True
    assert state['execution_available'] is False and state['isolation_verified'] is False
    assert [name for name,_ in calls]==['create','whoami','quota']
    assert token not in repr(result)


def test_separate_owner_space_credential_mismatch_does_not_read_quota(monkeypatch):
    import huggingface_hub
    monkeypatch.setenv('OWNER_HF_QUOTA_READ_ENABLED','true')
    monkeypatch.setenv('OWNER_HF_SEPARATE_SECRET_ENABLED','true')
    monkeypatch.setenv('OWNER_HF_EXPECTED_ACCOUNT','Unjuno')
    monkeypatch.setenv('HF_TOKEN','owner-private-fixture')
    class Api:
        def __init__(self,*,token): pass
        def whoami(self,*,token): return {'type':'user','name':'other'}
        def get_zero_gpu_quota(self,*,token): pytest.fail('wrong account must not read quota')
    monkeypatch.setattr(huggingface_hub,'HfApi',Api)
    state=adapter._dispatch_owner_hf_readiness({'owner_hf_readiness':{'runtime_seconds':30}})['machine_state']['owner_hf_readiness']
    assert state['quota_state']=='unknown' and state['configured_account_match'] is False


def test_readiness_does_not_expose_errors(monkeypatch):
    monkeypatch.setenv('OWNER_HF_QUOTA_READ_ENABLED', 'true')
    monkeypatch.setenv('OWNER_HF_EXPECTED_ACCOUNT', 'Unjuno')
    def failed():
        raise RuntimeError('secret-value-must-not-escape')
    owner_api(monkeypatch, failed)
    result = adapter._dispatch_owner_hf_readiness({'owner_hf_readiness': {'runtime_seconds': 30}})
    assert result['machine_state']['owner_hf_readiness']['quota_state'] == 'unknown'
    assert 'secret-value-must-not-escape' not in repr(result)
    for value in [True, 0, 61, '30']:
        with pytest.raises(ValueError):
            adapter._dispatch_owner_hf_readiness({'owner_hf_readiness': {'runtime_seconds': value}})


def test_unsigned_readiness_never_invokes_quota(monkeypatch):
    now = int(time.time())
    raw = canonical_json_bytes({'version': 1, 'key_id': 'test-key', 'owner': 'owner',
        'tool': 'experiment_capabilities', 'arguments': {'owner_hf_readiness': {'runtime_seconds': 30}},
        'nonce': '7' * 32, 'issued_at': now, 'expires_at': now + 60})
    monkeypatch.setattr(adapter, '_auth_key', lambda: ('test-key', b'x' * 32))
    monkeypatch.setattr(adapter, '_dispatch_owner_hf_readiness', lambda _: pytest.fail('must not invoke quota'))
    async def receive():
        return {'type': 'http.request', 'body': raw, 'more_body': False}
    request = Request({'type': 'http', 'method': 'POST', 'path': '/internal/sites/v1/tools/experiment_capabilities',
        'headers': [(b'x-gpu-control-sites-signature', ('0' * 64).encode())]}, receive)
    assert asyncio.run(adapter.invoke('experiment_capabilities', request)).status_code == 401


def test_signed_readiness_routes_without_creating_a_job(monkeypatch):
    import hashlib
    import hmac
    now, key = int(time.time()), b'x' * 32
    raw = canonical_json_bytes({'version': 1, 'key_id': 'test-key', 'owner': 'owner',
        'tool': 'experiment_capabilities', 'arguments': {'owner_hf_readiness': {'runtime_seconds': 30}},
        'nonce': '8' * 32, 'issued_at': now, 'expires_at': now + 60})
    signature = hmac.new(key, raw, hashlib.sha256).hexdigest()
    monkeypatch.setattr(adapter, '_auth_key', lambda: ('test-key', key))
    monkeypatch.setattr(adapter, 'nonce_store', type('Store', (), {'put': lambda *a, **kw: True})())
    monkeypatch.setattr(adapter, 'data_volume', type('Volume', (), {'commit': lambda *_: None})())
    monkeypatch.setenv('OWNER_HF_QUOTA_READ_ENABLED', 'true')
    monkeypatch.setenv('OWNER_HF_EXPECTED_ACCOUNT', 'Unjuno')
    quota = SimpleNamespace(remaining=60, overquota_used=0)
    owner_api(monkeypatch, lambda: quota)
    async def receive():
        return {'type': 'http.request', 'body': raw, 'more_body': False}
    request = Request({'type': 'http', 'method': 'POST', 'path': '/internal/sites/v1/tools/experiment_capabilities',
        'headers': [(b'x-gpu-control-sites-signature', signature.encode())]}, receive)
    state = asyncio.run(adapter.invoke('experiment_capabilities', request))['machine_state']['owner_hf_readiness']
    assert state['quota_state'] == 'sufficient'
    assert state['execution_available'] is False
    assert state['isolation_verified'] is False


def test_space_observation_requires_private_exact_owner_and_never_claims_gpu():
    info=SimpleNamespace(private=True,id='Unjuno/gpu-control-owner-eval',sha='a'*40,
        runtime=SimpleNamespace(stage='SLEEPING',hardware=None,requested_hardware='zero-a10g'))
    api=SimpleNamespace(space_info=lambda repo,timeout:info)
    assert adapter._private_space_observation(api,'Unjuno') == {
        'space_access':'verified','space_stage':'SLEEPING','space_revision':'a'*40,'zero_gpu_configured':True}
    assert adapter._private_space_observation(api,'other') == {'space_access':'unverified'}
    info.private=False
    assert adapter._private_space_observation(api,'Unjuno') == {'space_access':'unverified'}
