"""Exercise the deployed lookup protocol without a GPU, token or live call."""
from types import SimpleNamespace
import pytest

import owner_hf_channel as channel
from owner_hf_recovery import lookup_packet,receiver_tag,install_receipt_route,HOST,PATH
import provider_adapter as adapter


PIN = 'a' * 40
METADATA = dict(space_access='verified', space_stage='RUNNING', space_revision=PIN,
                zero_gpu_configured=True)


@pytest.fixture
def configured(monkeypatch):
    for k in ('OWNER_HF_SEPARATE_SECRET_ENABLED','OWNER_HF_RECOVERY_ENABLED','OWNER_HF_QUOTA_READ_ENABLED'):
        monkeypatch.setenv(k, 'true')
    monkeypatch.setenv('OWNER_HF_EXPECTED_ACCOUNT', 'Unjuno')
    monkeypatch.setenv('HF_TOKEN', 'hf_fixture')
    monkeypatch.setenv('OWNER_HF_TRANSPORT_KEY', '1' * 64)
    monkeypatch.setattr(channel.http.client, 'HTTPSConnection', lambda *a, **kw: pytest.fail('unexpected connection'))


@pytest.mark.parametrize('identity,pin,changes',[
    ('other', PIN, {}), ('Unjuno','b'*40,{}), ('Unjuno',PIN,{'space_stage':'SLEEPING'}),
    ('Unjuno',PIN,{'space_access':'unverified'}), ('Unjuno',PIN,{'zero_gpu_configured':False})])
def test_does_not_wake_or_contact_unpinned_space(configured,identity,pin,changes):
    assert channel.observe_receipt_channel(identity,pin,METADATA|changes)=='not_checked'


@pytest.mark.parametrize('outcome,expected',[
    (200,'verified_empty_lookup'),(302,'unavailable'),(401,'access_denied'),(403,'access_denied'),
    (404,'route_unavailable'),(503,'unavailable'),('altered','unverified_reply'),
    ('nonempty','unverified_reply'),('late','timeout'),('stale','unverified_reply')])
def test_check_through_adapter(configured,monkeypatch,outcome,expected):
    import huggingface_hub
    calls, closed = [], []
    class Probe:
        def __init__(self,host,timeout):
            assert host=='unjuno-gpu-control-owner-eval.hf.space' and timeout==5
        def request(self,method,path,body,headers):
            assert (method,path)==('POST','/internal/owner-evaluation/v1/receipt')
            assert headers['Authorization']=='Bearer hf_fixture'
            calls.append(body)
            if outcome=='late':
                raise TimeoutError('must not escape')
        def getresponse(self):
            reply=lookup_packet({},calls[0] if outcome=='stale' else calls[-1],bytes.fromhex('1'*64))
            if outcome=='altered':
                reply=bytes(32)
            if outcome=='nonempty':
                reply+=b'x'
            return SimpleNamespace(status=outcome if isinstance(outcome,int) else 200,read=lambda size:reply[:size])
        def close(self):
            closed.append(True)
    monkeypatch.setattr(channel.http.client,'HTTPSConnection',Probe)
    api=SimpleNamespace(whoami=lambda **kw:dict(type='user',name='Unjuno'),
        get_zero_gpu_quota=lambda **kw:SimpleNamespace(remaining=60,overquota_used=0),
        space_info=lambda name,**kw:SimpleNamespace(private=True,id=name,sha=PIN,
            runtime=SimpleNamespace(stage='RUNNING',hardware='zero-a10g',requested_hardware=None)))
    monkeypatch.setattr(huggingface_hub,'HfApi',lambda **kw:api)
    def ask():
        return adapter._dispatch_owner_hf_readiness({'owner_hf_readiness':{
            'runtime_seconds':30,'expected_space_revision':PIN}})['machine_state']['owner_hf_readiness']
    if outcome=='stale':
        assert ask()['receipt_channel']=='verified_empty_lookup'
    result=ask()
    assert result['receipt_channel']==expected and result['execution_available'] is False
    assert result['quota_state']=='sufficient' and 'hf_fixture' not in str(result)
    assert len(calls)==len(closed)==len(set(calls))==(2 if outcome=='stale' else 1)


def test_configuration_and_input_fail_closed(configured,monkeypatch):
    monkeypatch.delenv('OWNER_HF_RECOVERY_ENABLED')
    assert channel.observe_receipt_channel('unjuno',PIN,METADATA)=='not_configured'
    for bad in (None, [], 'main', 'A'*40):
        with pytest.raises(ValueError,match='invalid_hf_readiness'):
            adapter._dispatch_owner_hf_readiness({'owner_hf_readiness':{
                'runtime_seconds':30,'expected_space_revision':bad}})


def test_receiver_is_bound_to_lookup_revision_runtime_and_private_boot(configured,monkeypatch):
    from fastapi import FastAPI
    from starlette.testclient import TestClient
    key=bytes.fromhex('1'*64)
    digest='hf-python-sha256:'+'3'*64
    api=FastAPI()
    ready=[]
    install_receipt_route(api,store={},transport_key=key,receiver=lambda:ready[0] if ready else None)
    previous=[]
    class Local:
        def __init__(self,host,timeout):
            assert host==HOST
        def request(self,method,path,body,headers):
            assert path==PATH
            self.res=TestClient(api).post(path,content=body,headers=headers)
            self.status=self.res.status_code
        def getresponse(self):
            return self
        def read(self,n):
            return self.res.content[:n]
        def getheader(self,k):
            value=self.res.headers.get(k)
            if previous:
                return previous[0]
            if value:
                previous.append(value)
            return value
        def close(self):
            pass
    monkeypatch.setattr(channel.http.client,'HTTPSConnection',Local)
    def observe():
        return channel.observe_receipt_channel('Unjuno',PIN,METADATA,receiver_digest=digest)
    assert observe()=='receiver_unverified'
    ready.append((PIN,digest))
    assert observe()=='receiver_verified'
    assert observe()=='receiver_unverified'
    for bad in [('b'*40,digest),(PIN,'hf-python-sha256:'+'4'*64)]:
        previous.clear()
        ready[0]=bad
        assert observe()=='receiver_unverified'
    with pytest.raises(ValueError):
        receiver_tag(key,b'',PIN,digest)
