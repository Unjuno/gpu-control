import hashlib
import os
import sys
import time
import shutil
from types import SimpleNamespace

import pytest

import owner_hf_checkpoint_download as download


pytestmark=pytest.mark.skipif(sys.platform!='linux' or not all(hasattr(os,n) for n in ('waitid','P_PID','WEXITED','WNOHANG','WNOWAIT')),
                              reason='parent watchdog requires waitid without reaping')


def test_watchdog_returns_only_verified_bytes_and_removes_scratch(tmp_path,monkeypatch):
    script=tmp_path/'child.py'
    script.write_text("import sys\nsys.stdin.read()\nopen('checkpoint.pt','wb').write(b'abc')\n")
    monkeypatch.setattr(download,'_ENTRYPOINT',script)
    ref={'size_bytes':3,'sha256':hashlib.sha256(b'abc').hexdigest()}
    with download.bounded_checkpoint_download(ref,token='read-only',temporary_parent=tmp_path,
                                               deadline=time.monotonic()+3) as stream:
        assert stream.read()==b'abc'
    assert not list(tmp_path.glob('gpu-control-hf-download-*'))
    with pytest.raises(RuntimeError,match='checkpoint_reconciliation_mismatch'):
        with download.bounded_checkpoint_download({**ref,'sha256':'0'*64},token='read-only',
                temporary_parent=tmp_path,deadline=time.monotonic()+3):
            pytest.fail('mismatched bytes must not be returned')
    assert not list(tmp_path.glob('gpu-control-hf-download-*'))


def test_watchdog_kills_unresponsive_child_before_returning(tmp_path,monkeypatch):
    script=tmp_path/'child.py'
    script.write_text("import sys,time\nsys.stdin.read()\ntime.sleep(30)\n")
    monkeypatch.setattr(download,'_ENTRYPOINT',script)
    started=time.monotonic()
    with pytest.raises(TimeoutError,match='checkpoint_read_deadline_exceeded'):
        with download.bounded_checkpoint_download({'size_bytes':3,'sha256':'0'*64},token='read-only',
                temporary_parent=tmp_path,deadline=started+.2):
            pytest.fail('timed out child must not provide bytes')
    assert time.monotonic()-started < 3
    assert not list(tmp_path.glob('gpu-control-hf-download-*'))


def test_fixed_reader_checks_private_revision_and_streams_once(tmp_path,monkeypatch):
    entry=tmp_path/'entry.py'
    shutil.copyfile(download._ENTRYPOINT,entry)
    fake=tmp_path/'huggingface_hub.py'
    fake.write_text("from types import SimpleNamespace\n"
        "class HfApi:\n def __init__(self,**kw): pass\n"
        " def repo_info(self,**kw): return SimpleNamespace(private=True,sha=kw['revision'])\n"
        "def hf_hub_url(**kw): return 'https://huggingface.co/file'\n"
        "def get_hf_file_metadata(url,**kw): return SimpleNamespace(commit_hash='b'*40,size=3,location='https://transfer.xethub.hf.co/blob')\n")
    (tmp_path/'requests.py').write_text("class Response:\n status_code=200\n headers={'Content-Length':'3'}\n"
        " def iter_content(self,**kw): yield b'abc'\n def close(self): pass\n"
        "class Bag:\n def clear(self): pass\n"
        "class Session:\n def __init__(self): self.headers=Bag(); self.cookies=Bag()\n"
        " def get(self,url,**kw):\n  assert 'Authorization' not in kw['headers']; return Response()\n"
        " def close(self): pass\n")
    monkeypatch.setattr(download,'_ENTRYPOINT',entry)
    run='a'*32
    ref={'service':'huggingface_hub','repo_id':'example/private','repo_type':'model',
        'path_in_repo':f'runs/{run}/checkpoint.pt','revision':'b'*40,
        'sha256':hashlib.sha256(b'abc').hexdigest(),'size_bytes':3,'run_id':run,'source_sha':'c'*40,'private':True}
    with download.bounded_checkpoint_download(ref,token='read',temporary_parent=tmp_path,
                                               deadline=time.monotonic()+5) as stream:
        assert stream.read()==b'abc'
        assert os.fstat(stream.fileno()).st_nlink==1
    fake.write_text(fake.read_text().replace('private=True','private=False'))
    with pytest.raises(RuntimeError,match='checkpoint_download_failed'):
        with download.bounded_checkpoint_download(ref,token='read',temporary_parent=tmp_path,
                                                   deadline=time.monotonic()+5):
            pytest.fail('public revision must not be read')
    fake.write_text(fake.read_text().replace('private=False','private=True')
        .replace('https://transfer.xethub.hf.co/blob','https://example.invalid/blob'))
    with pytest.raises(RuntimeError,match='checkpoint_download_failed'):
        with download.bounded_checkpoint_download(ref,token='read',temporary_parent=tmp_path,
                                                   deadline=time.monotonic()+5):
            pytest.fail('path outside isolated scratch must not be read')
    assert not list(tmp_path.glob('gpu-control-hf-download-*'))


def test_streaming_strips_token_on_redirect_and_rejects_extra_bytes(tmp_path,monkeypatch):
    import owner_hf_checkpoint_download_entrypoint as worker
    monkeypatch.chdir(tmp_path)
    requests=[]
    class Response:
        def __init__(self,status,headers,chunks=()): self.status_code=status; self.headers=headers; self.chunks=chunks
        def iter_content(self,**kw): yield from self.chunks
        def close(self): pass
    class Bag:
        def clear(self): pass
    class Session:
        def __init__(self): self.headers=Bag(); self.cookies=Bag(); self.calls=0
        def get(self,url,**kw):
            requests.append((url,dict(kw['headers'])))
            self.calls+=1
            return (Response(302,{'Location':'https://transfer.xethub.hf.co/blob'}) if self.calls==1
                    else Response(200,{},(b'abc',)))
        def close(self): pass
    monkeypatch.setitem(sys.modules,'requests',SimpleNamespace(Session=Session))
    ref={'revision':'b'*40,'size_bytes':3,'sha256':hashlib.sha256(b'abc').hexdigest()}
    meta=SimpleNamespace(commit_hash='b'*40,size=3,location='https://huggingface.co/file')
    worker._download_exact(meta,ref,'secret')
    assert requests[0][1]['Authorization']=='Bearer secret'
    assert 'Authorization' not in requests[1][1]
    assert (tmp_path/'checkpoint.pt').read_bytes()==b'abc'
    (tmp_path/'checkpoint.pt').unlink()
    class Overrun(Session):
        def get(self,url,**kw): return Response(200,{},(b'abcd',))
    monkeypatch.setitem(sys.modules,'requests',SimpleNamespace(Session=Overrun))
    with pytest.raises(ValueError,match='invalid_checkpoint'):
        worker._download_exact(meta,ref,'secret')
    assert (tmp_path/'checkpoint.pt').stat().st_size==0
