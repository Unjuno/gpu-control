import json
from types import SimpleNamespace

import pytest
import owner_kaggle_export_sandbox as module


def setup(monkeypatch, *, fail_write=False):
    calls, writes = [], []
    class Input:
        def write(self, value):
            if fail_write:
                raise OSError('sensitive provider error')
            writes.append(value)
        def write_eof(self): writes.append('eof')
        def drain(self): writes.append('drain')
    sandbox = SimpleNamespace(object_id='sb-12345678', stdin=Input())
    modal = SimpleNamespace(Image=SimpleNamespace(from_id=lambda value:value),
        Sandbox=SimpleNamespace(create=lambda *args,**kwargs: calls.append((args,kwargs)) or sandbox))
    monkeypatch.setattr(module, 'validate_kaggle_checkpoint_export_request',
                        lambda owner,args,account,artifact_repo: {'export_binding':'b'*64})
    arguments={'run_id':'a'*32,'plan_fingerprint':'c'*64}
    return modal,calls,writes,arguments


def test_export_sandbox_is_fixed_and_returns_single_sender(monkeypatch):
    modal,calls,writes,args=setup(monkeypatch)
    result=module.start_export_sandbox(modal=modal,app='app',image_id='im-12345678',owner='owner',
        arguments=args,account='user',artifact_repo='owner/private',kaggle_secret='k',hf_secret='h',ephemeral_admin=True)
    assert result=={'state':'running','sandbox_id':'sb-12345678'} and len(calls)==1
    command,kwargs=calls[0]
    assert command==('python','/root/site-modal/owner_kaggle_export_entrypoint.py')
    assert kwargs['memory']==(4096,4096) and kwargs['timeout']==300 and kwargs['runtime']=='gvisor'
    assert kwargs['secrets']==['k','h'] and kwargs['env']['GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN']=='true'
    assert kwargs['env']['HF_XET_CLIENT_LEGACY_DIRECT_XORB_UPLOAD']=='1'
    assert set(kwargs['outbound_domain_allowlist'])=={
        'api.kaggle.com','www.kaggle.com','www.kaggleusercontent.com','huggingface.co',
        'cas-server.xethub.hf.co','transfer.xethub.hf.co','cas-server.xethub-eu.hf.co',
        'transfer.xethub-eu.hf.co','us.aws.cdn.hf.co','us.gcp.cdn.hf.co',
        'cdn-lfs-us-1.hf.co','cdn-lfs-eu-1.hf.co'}
    assert json.loads(writes[0])=={'owner':'owner','arguments':args} and writes[1:]==['eof','drain']


def test_lost_stdin_does_not_create_replacement_or_expose_provider_error(monkeypatch):
    modal,calls,_,args=setup(monkeypatch,fail_write=True)
    result=module.start_export_sandbox(modal=modal,app='app',image_id='im-12345678',owner='owner',
        arguments=args,account='user',artifact_repo='owner/private',kaggle_secret='k',hf_secret='h',ephemeral_admin=False)
    assert result=={'state':'uncertain','sandbox_id':'sb-12345678'} and len(calls)==1


def test_invalid_config_rejected_before_creation(monkeypatch):
    modal,calls,_,args=setup(monkeypatch)
    with pytest.raises(ValueError):
        module.start_export_sandbox(modal=modal,app='app',image_id='invalid',owner='owner',arguments=args,
            account='user',artifact_repo='owner/private',kaggle_secret='k',hf_secret='h',ephemeral_admin=True)
    assert calls==[]


def test_real_export_binding_prevents_cross_owner_or_destination(monkeypatch):
    from test_owner_kaggle_export_entrypoint import request
    calls=[]
    sandbox=SimpleNamespace(object_id='sb-12345678',stdin=SimpleNamespace(
        write=lambda _:None,write_eof=lambda:None,drain=lambda:None))
    modal=SimpleNamespace(Image=SimpleNamespace(from_id=lambda x:x),
        Sandbox=SimpleNamespace(create=lambda *args,**kwargs:calls.append((args,kwargs)) or sandbox))
    args=request()
    base=dict(modal=modal,app='app',image_id='im-12345678',arguments=args,account='UnjunoOrg',
              artifact_repo='example/private',kaggle_secret='k',hf_secret='h',ephemeral_admin=False)
    for change in ({'owner':'another-owner'}, {'owner':'owner','artifact_repo':'example/other'}):
        with pytest.raises(ValueError):
            module.start_export_sandbox(**{**base,**change})
    assert calls==[]
    assert module.start_export_sandbox(**base,owner='owner')['state']=='running'
    assert len(calls)==1
