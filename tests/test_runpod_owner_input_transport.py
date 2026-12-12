import asyncio
import hashlib
import io
from pathlib import Path
import sys
import time
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).parents[1]/'workloads/runpod-owner'))
import input_transport as transport


def fake_http(monkeypatch,*,status=200,body=b'archive',checksum=None,delay=0,header_delay=0):
    calls=[]
    class Response:
        def __init__(self):
            self.status=status;self.body=io.BytesIO(body);self.content=self
            self.headers={'Content-Length':str(len(body)),
              'X-Gpu-Control-Sha256':checksum or hashlib.sha256(body).hexdigest()}
        async def __aenter__(self):
            if header_delay: await asyncio.sleep(header_delay)
            return self
        async def __aexit__(self,*_args): pass
        async def read(self,n):
            if delay: await asyncio.sleep(delay)
            return self.body.read(n)
    class Session:
        def __init__(self,*,timeout,trust_env): assert trust_env is False
        async def __aenter__(self): return self
        async def __aexit__(self,*_args): pass
        def post(self,url,*,json,allow_redirects):
            calls.append((url,allow_redirects));return Response()
    monkeypatch.setitem(sys.modules,'aiohttp',SimpleNamespace(ClientSession=Session,ClientTimeout=lambda **kw:kw))
    return calls


def test_transport_streams_once_and_rejects_tampering(monkeypatch):
    calls=fake_http(monkeypatch)
    client=transport.OwnerInputTransport('b'*64,bytes(32));output=io.BytesIO()
    assert asyncio.run(client('a'*32,'c'*64,'source',output,deadline=time.monotonic()+30)) is True
    assert output.getvalue()==b'archive'
    assert asyncio.run(client('a'*32,'c'*64,'source',io.BytesIO(),deadline=time.monotonic()+30)) is False
    assert calls==[('https://'+transport._HOST+transport._PATH,False)]
    fake_http(monkeypatch,checksum='0'*64)
    assert asyncio.run(client('a'*32,'c'*64,'wheelhouse',io.BytesIO(),deadline=time.monotonic()+30)) is False
    client.close();assert bytes(client._key)==bytes(32)


def test_transport_rejects_redirects(monkeypatch):
    fake_http(monkeypatch,status=302)
    client=transport.OwnerInputTransport('b'*64,bytes(32))
    assert asyncio.run(client('a'*32,'c'*64,'source',io.BytesIO(),deadline=time.monotonic()+30)) is False


def test_total_deadline_bounds_headers_and_slow_body(monkeypatch):
    for kwargs in ({'header_delay':0.1},{'delay':0.1}):
        fake_http(monkeypatch,**kwargs)
        client=transport.OwnerInputTransport('b'*64,bytes(32));output=io.BytesIO()
        assert asyncio.run(client('a'*32,'c'*64,'source',output,deadline=time.monotonic()+0.01)) is False
        assert output.getvalue()==b''
