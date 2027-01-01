import base64
import hashlib
import hmac
import io
import json

import pytest

import owner_runpod_stage_transport as module
from canonical_json import canonical_json_bytes


def fixture():
    payload=b'pinned source'
    digest=hashlib.sha256(payload).hexdigest()
    plan={'run_id':'a'*32,'owner_binding_sha256':'b'*64,'source_sha256':digest}
    fingerprint=hashlib.sha256(canonical_json_bytes(plan)).hexdigest()
    return payload,digest,plan,fingerprint,b'k'*32


def test_streams_signed_bound_metadata_once(monkeypatch):
    payload,digest,plan,fingerprint,key=fixture()
    calls=[]
    class Response:
        status=200
        def __enter__(self): return self
        def __exit__(self,*_args): pass
        def read(self,_limit): return json.dumps({'accepted':True,'kind':'source','sha256':digest,'size_bytes':len(payload)}).encode()
    class Opener:
        def open(self,request,timeout):
            calls.append(request)
            assert request.full_url==module._STAGE_URL and request.method=='POST' and timeout==30
            assert request.get_header('Content-length')==str(len(payload))
            metadata=request.get_header('X-gpu-control-stage')
            body=json.loads(base64.urlsafe_b64decode(metadata+'='*((-len(metadata))%4)))
            message='\n'.join(('gpu-control/runpod-owner-stage/v1',plan['run_id'],fingerprint,
                plan['owner_binding_sha256'],'source',str(len(payload)),digest,'100')).encode('ascii')
            assert hmac.compare_digest(body['signature'],hmac.new(key,message,hashlib.sha256).hexdigest())
            assert request.data.read()==payload
            return Response()
    monkeypatch.setattr(module.urllib.request,'build_opener',lambda *_args:Opener())
    transport=module.OwnerRunpodStageTransport(key,plan,fingerprint)
    try:
        assert transport.upload('source',io.BytesIO(payload),len(payload),digest,now=100)
        with pytest.raises(ValueError): transport.upload('source',io.BytesIO(payload),len(payload),digest,now=100)
        assert len(calls)==1
    finally: transport.close()
    assert not any(transport._key)


def test_ambiguous_upload_is_not_retried_and_wrong_binding_is_rejected(monkeypatch):
    payload,digest,plan,fingerprint,key=fixture();calls=[]
    class Opener:
        def open(self,*_args,**_kwargs): calls.append(1);raise OSError('connection lost')
    monkeypatch.setattr(module.urllib.request,'build_opener',lambda *_args:Opener())
    with pytest.raises(ValueError): module.OwnerRunpodStageTransport(key,plan,'0'*64)
    transport=module.OwnerRunpodStageTransport(key,plan,fingerprint)
    try:
        assert not transport.upload('source',io.BytesIO(payload),len(payload),digest,now=100)
        with pytest.raises(ValueError): transport.upload('source',io.BytesIO(payload),len(payload),digest,now=100)
        assert calls==[1]
    finally: transport.close()


def test_large_input_is_split_signed_and_not_completed_on_corruption(monkeypatch):
    payload,digest,plan,fingerprint,key=fixture();calls=[]
    monkeypatch.setattr(module,'_MULTIPART_THRESHOLD',4)
    monkeypatch.setattr(module,'_PART_BYTES',5)
    class Response:
        status=200
        def __init__(self,value): self.value=value
        def __enter__(self): return self
        def __exit__(self,*_args): pass
        def read(self,_limit): return json.dumps(self.value).encode()
    class Opener:
        def open(self,request,timeout):
            assert request.full_url==module._MULTIPART_URL and timeout==30
            encoded=request.get_header('X-gpu-control-stage')
            body=json.loads(base64.urlsafe_b64decode(encoded+'='*((-len(encoded))%4)))
            action=body['action'];part=request.data
            message='\n'.join(('gpu-control/runpod-owner-multipart/v1',action,plan['run_id'],fingerprint,
              plan['owner_binding_sha256'],'source',str(len(payload)),digest,str(body['part_number']),
              str(len(part)),body['part_sha256'],'100')).encode('ascii')
            assert hmac.compare_digest(body['signature'],hmac.new(key,message,hashlib.sha256).hexdigest())
            assert body['part_sha256']==(hashlib.sha256(part).hexdigest() if part else '')
            calls.append((action,part))
            if action=='begin': return Response({'accepted':True,'state':'uploading','part_count':3})
            if action=='part': return Response({'accepted':True,'state':'ready','part_number':body['part_number']})
            return Response({'accepted':True,'state':'ready','kind':'source','sha256':digest,'size_bytes':len(payload)})
    monkeypatch.setattr(module.urllib.request,'build_opener',lambda *_args:Opener())
    transport=module.OwnerRunpodStageTransport(key,plan,fingerprint)
    try:
        assert transport.upload('source',io.BytesIO(payload),len(payload),digest,now=100)
        assert [action for action,_ in calls]==['begin','part','part','part','complete']
        assert b''.join(part for action,part in calls if action=='part')==payload
    finally: transport.close()
    calls.clear();transport=module.OwnerRunpodStageTransport(key,plan,fingerprint)
    try:
        assert not transport.upload('source',io.BytesIO(b'x'*len(payload)),len(payload),digest,now=100)
        assert calls[-1][0]=='part'
    finally: transport.close()
