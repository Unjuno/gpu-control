import asyncio
import hashlib
import io
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).parents[1]/'workloads/runpod-owner'))
import input_transport as transport


def test_transport_streams_once_and_rejects_tampering(monkeypatch):
    calls=[]
    class Response:
        status=200
        def __init__(self): self.body=io.BytesIO(b'archive')
        def getheader(self,name,default=''):
            return {'Content-Length':'7','X-Gpu-Control-Sha256':hashlib.sha256(b'archive').hexdigest()}.get(name,default)
        def read(self,n): return self.body.read(n)
    class Connection:
        def __init__(self,host,**_kwargs): assert host==transport._HOST
        def request(self,method,path,**_kwargs): calls.append((method,path))
        def getresponse(self): return Response()
        def close(self): pass
    monkeypatch.setattr(transport.http.client,'HTTPSConnection',Connection)
    client=transport.OwnerInputTransport('b'*64,bytes(32))
    output=io.BytesIO()
    assert asyncio.run(client('a'*32,'c'*64,'source',output)) is True
    assert output.getvalue()==b'archive'
    assert asyncio.run(client('a'*32,'c'*64,'source',io.BytesIO())) is False
    assert calls==[('POST','/internal/runpod/owner-input')]
    class BadResponse(Response):
        def getheader(self,name,default=''):
            return '0'*64 if name=='X-Gpu-Control-Sha256' else super().getheader(name,default)
    monkeypatch.setattr(Connection,'getresponse',lambda _self:BadResponse())
    assert asyncio.run(client('a'*32,'c'*64,'wheelhouse',io.BytesIO())) is False
    client.close()
    assert bytes(client._key)==bytes(32)


def test_transport_rejects_redirects_and_oversized_content(monkeypatch):
    class Response:
        status=302
        def getheader(self,name,default=''): return '999999999999' if name=='Content-Length' else '0'*64
    class Connection:
        def __init__(self,*_args,**_kwargs): pass
        def request(self,*_args,**_kwargs): pass
        def getresponse(self): return Response()
        def close(self): pass
    monkeypatch.setattr(transport.http.client,'HTTPSConnection',Connection)
    client=transport.OwnerInputTransport('b'*64,bytes(32))
    assert asyncio.run(client('a'*32,'c'*64,'source',io.BytesIO())) is False
