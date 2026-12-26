import subprocess
import sys

import pytest

from prepare_hf_space import ROOT,build


def test_private_space_bundle(tmp_path):
    commit=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip()
    dest=tmp_path/'space'
    with pytest.raises(ValueError):
        build('main',dest)
    files=build(commit,dest)
    assert set(files)=={p.name for p in dest.iterdir()}
    assert 'sdk_version: 6.32.0' in (dest/'README.md').read_text()
    assert 'provider_adapter.py' not in files and 'owner_hf_dispatch.py' not in files
    with pytest.raises(FileExistsError):
        build(commit,dest)
    subprocess.run([sys.executable,'-I','-c',r'''
import pathlib,sys,os,types
sys.path.insert(0,str(pathlib.Path.cwd()))
import app,verified_evaluation
from runtime_identity import runtime_identity
import hmac,json
class Pairing:
    def __init__(self,host,timeout):
        assert host=='gpu-control-sites.unjuno.chatgpt.site' and timeout==5
    def request(self,method,path,body,headers):
        assert method=='POST' and path=='/internal/hf/pairing'
        assert headers=={'Content-Type':'application/json'}
        p=json.loads(body)
        assert len(body)<512 and set(p)=={'digest','nonce','issued_at','signature'}
        assert p['digest']==runtime_identity() and len(p['nonce'])==32
        signed='\n'.join(('gpu-control/hf-pair/v1',p['digest'],p['nonce'],str(p['issued_at']))).encode('ascii')
        assert hmac.compare_digest(hmac.digest(b'x'*32,signed,'sha256').hex(),p['signature'])
    def getresponse(self):
        return types.SimpleNamespace(status=response_code)
    def close(self):
        pass
for response_code in (204,200,302,403,503):
    assert app.check_sites_pairing(b'x'*32,connect=Pairing) is (response_code==204)
import platform
os.environ.update(HF_SPACE_ID='Unjuno/gpu-control-owner-eval',HF_SPACE_HOST=app.HOST)
# The real import path previously raised NameError even though the standalone
# rendering and tests with a replacement probe passed.
bootstrap=app.private_api()
expected='fixture_passed' if sys.platform=='linux' and platform.machine()=='x86_64' else 'policy_unavailable'
assert bootstrap.state.bootstrap_probe==expected
assert not bootstrap.routes and 'spaces' not in sys.modules and 'space_parent' not in sys.modules
for config in [dict(OWNER_HF_EXECUTION_ENABLED='true'),dict(OWNER_HF_TRANSPORT_KEY='a'*64),
               dict(OWNER_HF_TRANSPORT_KEY=''),dict(OWNER_HF_CLAIM_KEY='b'*64),
               dict(OWNER_HF_TRANSPORT_KEY='a'*64,OWNER_HF_CLAIM_KEY='a'*64)]:
    os.environ.update(config)
    try:
        app.private_api()
    except RuntimeError as exc:
        assert str(exc)=='invalid_space_configuration'
    else:
        raise AssertionError('unsafe bootstrap')
    finally:
        for name in config:
            del os.environ[name]
# Keep the authenticated routes on the platform's single Gradio listener.
import contextlib, runpy
options={}
sys.modules['gradio']=types.SimpleNamespace(
    Blocks=lambda **kwargs: contextlib.nullcontext(types.SimpleNamespace(launch=lambda **kwargs:options.update(kwargs))),
    Markdown=lambda *args: None)
registered=[]
def register(*,duration):
    assert callable(duration)
    def decorate(fn):
        registered.append((fn.__module__,fn.__name__))
        def forbidden(*args,**kwargs):
            raise AssertionError('GPU invoked at startup')
        return forbidden
    return decorate
sys.modules['spaces']=types.SimpleNamespace(GPU=register)
import importlib.metadata
original_version=importlib.metadata.version
importlib.metadata.version=lambda name:'0.52.1' if name=='spaces' else original_version(name)
class Client:
    def release(self):
        raise AssertionError('unrequested SDK call')
sys.modules['spaces.zero.api']=types.SimpleNamespace(APIClient=Client)
entry=runpy.run_path('app.py',run_name='__main__')
assert entry['demo'] is not None
assert registered==[('space_parent','_compute')]
assert options['app_kwargs']['routes']==[]
os.environ.update(OWNER_HF_TRANSPORT_KEY='a'*64,OWNER_HF_CLAIM_KEY='b'*64)
api=app.private_api()
assert [r.path for r in api.routes]==['/internal/owner-evaluation/v1/receipt']
app.launch(app.build_page(api),api)
assert options['share'] is False and 'server_port' not in options
assert options['app_kwargs']['openapi_url'] is None
assert [r.path for r in options['app_kwargs']['routes']]==['/internal/owner-evaluation/v1/receipt']
os.environ['OWNER_HF_EXECUTION_ENABLED']='true'
try:
    app.private_api()
except RuntimeError as e:
    assert str(e)=='unverified_space_runtime'
else:
    raise AssertionError()
os.environ.update(HF_SPACE_FLAVOR='zero-a10g',OWNER_HF_VERIFIED_REVISION='a'*40,
                  OWNER_HF_VERIFIED_RUNTIME=runtime_identity())
import space_probe
space_probe.probe_child_policy=lambda:dict(state='fixture_passed')
assert len(app.private_api().routes)==2
assert registered==[('space_parent','_compute')]
key='hf-eval-v1:'+'1'*32+':'+'2'*64
cache=app.ReceiptCache()
assert cache.put(key,b'first',skip_if_exists=True)
assert not cache.put(key,b'second',skip_if_exists=True)
assert cache.get(key)==b'first'
'''],cwd=dest,env={'PATH':'/usr/bin:/bin'},check=True,timeout=30)
