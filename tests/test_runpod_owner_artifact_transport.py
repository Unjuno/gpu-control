import asyncio
import hashlib
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / 'workloads/runpod-owner'))
from artifact_transport import OwnerArtifactTransport, artifact_envelope

RUN, WORKER, OWNER, KEY = 'a'*32, 'b'*64, 'c'*64, bytes([7])*32


def test_signature_matches_sites_implementation():
    envelope=artifact_envelope('a'*32,'c'*64,'d'*64,'metrics.json',1,'f'*64,100,KEY)
    assert envelope['signature']=='f5827a7a3e87a8b0b78a0bc07f58b99d5711e7ea302335ef45730020cfc0df48'


def test_worker_never_retries_an_ambiguous_artifact_upload():
    transport = OwnerArtifactTransport(WORKER, KEY)
    data=b'checkpoint'; digest=hashlib.sha256(data).hexdigest(); requests=[]
    def send(envelope, stream):
        requests.append((envelope, stream.read()))
        return None
    with patch.object(OwnerArtifactTransport, '_send_once', side_effect=send):
        async def run():
            first=await transport(RUN, OWNER, 'checkpoint/model.pt',io.BytesIO(data),len(data),digest)
            again=await transport(RUN, OWNER, 'checkpoint/model.pt',io.BytesIO(data),len(data),digest)
            return first,again
        assert asyncio.run(run()) == (None,None)
    assert len(requests)==1 and requests[0][1]==data
    assert requests[0][0]['worker_fingerprint']==WORKER
    assert requests[0][0]['owner_binding_sha256']==OWNER
    transport.close(); assert transport._key==bytes(32)


def test_transport_streams_to_fixed_site_and_requires_a_matching_receipt():
    data=b'checkpoint'; digest=hashlib.sha256(data).hexdigest(); path='checkpoint/model.pt'
    envelope=artifact_envelope(RUN,WORKER,OWNER,path,len(data),digest,100,KEY)
    class Response:
        status=200
        def read(self, _): return json.dumps({'artifact_id':hashlib.sha256(path.encode()).hexdigest(),
            'size_bytes':len(data),'sha256':digest,'durable':True}).encode()
    class Connection:
        def __init__(self, host, timeout, context):
            assert host=='gpu-control-sites.unjuno.chatgpt.site' and timeout==30
            self.body=bytearray()
        def putrequest(self,method,path): assert (method,path)==('POST','/internal/runpod/owner-artifact')
        def putheader(self,*_): pass
        def endheaders(self): pass
        def send(self,data): self.body.extend(data)
        def getresponse(self): assert self.body==data; return Response()
        def close(self): pass
    with patch('artifact_transport.http.client.HTTPSConnection',Connection):
        receipt=OwnerArtifactTransport._send_once(envelope,io.BytesIO(data))
    assert receipt['durable'] is True and receipt['sha256']==digest


@pytest.mark.parametrize('path', ['../x','/checkpoint/a','artifacts/../x','arbitrary.txt','checkpoint/../../x'])
def test_rejects_undeclared_path_shapes(path):
    with pytest.raises(ValueError):
        artifact_envelope(RUN,WORKER,OWNER,path,1,'d'*64,100,KEY)
