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
