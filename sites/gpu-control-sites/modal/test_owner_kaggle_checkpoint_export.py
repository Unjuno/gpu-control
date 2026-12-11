import hashlib
import time
from types import SimpleNamespace

import pytest

import owner_kaggle_checkpoint_export as export


RUN = 'a' * 32
SOURCE = 'b' * 40
DATA = b'checkpoint data'
SHA = hashlib.sha256(DATA).hexdigest()
DESCRIPTOR = {'filename':'checkpoint.pt', 'size_bytes':len(DATA), 'sha256':SHA}


class Response:
    def __init__(self, data=DATA, status=200):
        self.status_code = status
        self.headers = {'Content-Length':str(len(data))}
        self.data = data
    def iter_content(self, chunk_size):
        yield self.data[:5]
        yield self.data[5:]
    def close(self):
        pass


class Store:
    def __init__(self): self.calls = 0
    def publish(self, path, *, repo_id, path_in_repo, run_id, source_sha):
        self.calls += 1
        assert path.read_bytes() == DATA
        return {'service':'huggingface_hub','repo_id':repo_id,'repo_type':'model',
            'path_in_repo':path_in_repo,'revision':'c'*40,'sha256':SHA,'size_bytes':len(DATA),
            'run_id':run_id,'source_sha':source_sha,'private':True}


def options(tmp_path, store, **changes):
    return {'owner':'example','run_id':RUN,'version':1,'descriptor':DESCRIPTOR,
        'source_sha':SOURCE,'artifact_store':store,'repo_id':'example/private',
        'scratch_root':tmp_path,'deadline':time.monotonic()+60,
        'observe_exact':lambda owner,run,version:{'kernel_id':f'{owner}/gc-run-{run}',
            'private':True,'versionNumber':version,'status':'complete'},
        'fetch':lambda *args,**kwargs:Response(), **changes}


def test_verified_checkpoint_is_exported_once_and_scratch_removed(tmp_path, monkeypatch):
    monkeypatch.setattr(export,'_list_allowed_urls',lambda *_args:{'checkpoint/checkpoint.pt':'trusted-internal-url'})
    store=Store()
    receipt=export.export_owner_kaggle_checkpoint(None,**options(tmp_path,store))
    assert receipt['path_in_repo']==f'runs/{RUN}/checkpoint.pt'
    assert receipt['sha256']==SHA and receipt['revision']=='c'*40 and receipt['private'] is True
    assert store.calls==1 and list(tmp_path.iterdir())==[]


@pytest.mark.parametrize('change', ['bad_hash','short','status','changed_identity','expired'])
def test_bad_or_changed_evidence_never_publishes(tmp_path, monkeypatch, change):
    monkeypatch.setattr(export,'_list_allowed_urls',lambda *_args:{'checkpoint/checkpoint.pt':'trusted-internal-url'})
    store=Store()
    overrides={}
    if change=='bad_hash': overrides['descriptor']={**DESCRIPTOR,'sha256':'f'*64}
    if change=='short': overrides['fetch']=lambda *_args,**_kwargs:Response(DATA[:-1])
    if change=='status': overrides['fetch']=lambda *_args,**_kwargs:Response(status=302)
    if change=='expired': overrides['deadline']=time.monotonic()-1
    if change=='changed_identity':
        statuses=iter(['complete','error'])
        overrides['observe_exact']=lambda owner,run,version:{'kernel_id':f'{owner}/gc-run-{run}',
            'private':True,'versionNumber':version,'status':next(statuses)}
    with pytest.raises((ValueError,TimeoutError)):
        export.export_owner_kaggle_checkpoint(None,**options(tmp_path,store,**overrides))
    assert store.calls==0 and list(tmp_path.iterdir())==[]


def test_untrusted_export_receipt_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(export,'_list_allowed_urls',lambda *_args:{'checkpoint/checkpoint.pt':'trusted-internal-url'})
    class BadStore(Store):
        def publish(self,*args,**kwargs):
            return {**super().publish(*args,**kwargs),'private':False}
    with pytest.raises(ValueError,match='checkpoint_export_receipt_invalid'):
        export.export_owner_kaggle_checkpoint(None,**options(tmp_path,BadStore()))
    assert list(tmp_path.iterdir())==[]


def test_stream_failure_does_not_disclose_signed_url_or_publish(tmp_path, monkeypatch):
    monkeypatch.setattr(export,'_list_allowed_urls',lambda *_args:{
        'checkpoint/checkpoint.pt':'https://storage.googleapis.com/file?signature=secret-marker'})
    class BrokenResponse(Response):
        def iter_content(self, chunk_size):
            yield DATA[:5]
            raise RuntimeError('https://storage.googleapis.com/file?signature=secret-marker')
        def close(self):
            raise RuntimeError('https://storage.googleapis.com/file?signature=secret-marker')
    store=Store()
    with pytest.raises(ValueError) as error:
        export.export_owner_kaggle_checkpoint(None,**options(tmp_path,store,
            fetch=lambda *_args,**_kwargs:BrokenResponse()))
    assert str(error.value)=='checkpoint_export_download_failed'
    assert error.value.__suppress_context__ is True
    assert store.calls==0 and list(tmp_path.iterdir())==[]


def test_export_uses_private_hub_store_and_immutable_redownload(tmp_path, monkeypatch):
    from provider_runtime import ProviderSettings
    from provider_runtime.huggingface_artifacts import HuggingFaceArtifactStore
    monkeypatch.setattr(export,'_list_allowed_urls',lambda *_args:{'checkpoint/checkpoint.pt':'trusted-internal-url'})
    scratch=tmp_path/'scratch'; scratch.mkdir()
    hub=tmp_path/'hub'; downloads=[]; uploads=[]
    class Api:
        def repo_info(self,**kwargs): return SimpleNamespace(private=True,sha='c'*40)
        def file_exists(self,**kwargs): return False
        def upload_file(self,**kwargs):
            uploads.append(kwargs['path_in_repo'])
            hub.write_bytes(Path(kwargs['path_or_fileobj']).read_bytes())
            return SimpleNamespace(oid='c'*40)
    from pathlib import Path
    def download(**kwargs):
        downloads.append(kwargs['revision'])
        return str(hub)
    store=HuggingFaceArtifactStore(ProviderSettings(hf_artifact_write_token='test-only',
        hf_artifact_repositories=('example/private',)),api=Api(),downloader=download,max_bytes=1024)
    receipt=export.export_owner_kaggle_checkpoint(None,**options(scratch,store))
    assert receipt['sha256']==SHA and receipt['revision']=='c'*40
    assert downloads==['c'*40] and hub.read_bytes()==DATA and list(scratch.iterdir())==[]
    # Model a lost response: recover the existing immutable file without another upload.
    recovered=store.reconcile_checkpoint(repo_id='example/private',run_id=RUN,source_sha=SOURCE,
        expected_sha256=SHA,expected_size=len(DATA))
    assert recovered==receipt and uploads==[f'runs/{RUN}/checkpoint.pt']


def test_export_streams_checkpoint_larger_than_normal_readback_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(export,'_list_allowed_urls',lambda *_args:{'checkpoint/checkpoint.pt':'trusted-internal-url'})
    block=b'x'*(1024*1024); count=65
    digest=hashlib.sha256()
    for _ in range(count): digest.update(block)
    checksum=digest.hexdigest(); size=len(block)*count
    class LargeResponse:
        status_code=200
        headers={'Content-Length':str(size)}
        def iter_content(self,chunk_size):
            for _ in range(count): yield block
        def close(self): pass
    class LargeStore:
        def publish(self,path,*,repo_id,path_in_repo,run_id,source_sha):
            assert path.stat().st_size==size
            actual=hashlib.sha256()
            with path.open('rb') as stream:
                for chunk in iter(lambda:stream.read(1024*1024),b''): actual.update(chunk)
            assert actual.hexdigest()==checksum
            return {'service':'huggingface_hub','repo_id':repo_id,'repo_type':'model',
                'path_in_repo':path_in_repo,'revision':'c'*40,'sha256':checksum,'size_bytes':size,
                'run_id':run_id,'source_sha':source_sha,'private':True}
    receipt=export.export_owner_kaggle_checkpoint(None,**options(tmp_path,LargeStore(),
        descriptor={'filename':'checkpoint.pt','size_bytes':size,'sha256':checksum},
        fetch=lambda *_args,**_kwargs:LargeResponse()))
    assert receipt['size_bytes']==65*1024*1024 and list(tmp_path.iterdir())==[]


def test_validated_plan_verifies_exact_private_runner_before_export(tmp_path, monkeypatch):
    from canonical_json import canonical_json_bytes
    from owner_kaggle_kernel_stage import stage_owner_kernel
    monkeypatch.setattr(export,'_list_allowed_urls',lambda *_args:{'checkpoint/checkpoint.pt':'trusted-internal-url'})
    kernel=tmp_path/'kernel'; scratch=tmp_path/'scratch'; scratch.mkdir()
    staged=stage_owner_kernel(kernel,owner='example',run_id=RUN,accelerator='NvidiaTeslaT4',
        source_sha256='1'*64,manifest_sha256='2'*64,lock_sha256='3'*64,
        wheelhouse_sha256='4'*64,entrypoint='train.py',runtime_seconds=60)
    fingerprint='f'*64
    plan={'run_id':RUN,'provider':'kaggle','execution_kind':'owner_selected_python',
        'kaggle_owner':'example','accelerator':'NvidiaTeslaT4','commit':SOURCE,
        'paid_fallback_allowed':False,'provider_max_cost_microusd':0,
        'manifest':{'task':'train','outputs':['metrics.json','checkpoint/checkpoint.pt']}}
    owned={'owner':'owner','run_id':RUN,'fingerprint':fingerprint,'commit':SOURCE,'account':'example',
        'version':1,'accelerator':'NvidiaTeslaT4','runner_sha256':staged['runner_sha256'],
        'artifact_paths':[],'descriptor':DESCRIPTOR}
    binding=hashlib.sha256(canonical_json_bytes(['kaggle-checkpoint-export-v1','owner',RUN,
        fingerprint,SOURCE,'example/private',SHA,len(DATA)])).hexdigest()
    args={'run_id':RUN,'plan_fingerprint':fingerprint,'approved_plan':plan,'kaggle_receipt':owned,
        'artifact_repo':'example/private','export_binding':binding}
    calls=[]
    def observe(ref):
        calls.append(ref)
        return {'kernel_id':f'example/gc-run-{RUN}','private':True,'versionNumber':1,'status':'complete'}
    def pull(ref):
        assert ref==f'example/gc-run-{RUN}/1'
        return kernel
    store=Store()
    with pytest.raises(ValueError):
        export.export_verified_owner_kaggle_checkpoint(None,sites_owner='other',signed_args=args,
            account='example',artifact_repo='example/private',artifact_store=store,
            scratch_root=scratch,observe_exact=observe,pull_exact=pull,deadline=time.monotonic()+60,
            fetch=lambda *_args,**_kwargs:Response())
    assert calls==[] and store.calls==0
    result=export.export_verified_owner_kaggle_checkpoint(None,sites_owner='owner',signed_args=args,
        account='example',artifact_repo='example/private',artifact_store=store,
        scratch_root=scratch,observe_exact=observe,pull_exact=pull,deadline=time.monotonic()+60,
        fetch=lambda *_args,**_kwargs:Response())
    assert result['sha256']==SHA and store.calls==1 and len(calls)==4
    (kernel/'runner.py').write_text('unexpected replacement')
    with pytest.raises(ValueError,match='kernel_not_verified'):
        export.export_verified_owner_kaggle_checkpoint(None,sites_owner='owner',signed_args=args,
            account='example',artifact_repo='example/private',artifact_store=store,
            scratch_root=scratch,observe_exact=observe,pull_exact=pull,deadline=time.monotonic()+60,
            fetch=lambda *_args,**_kwargs:Response())
    assert store.calls==1 and list(scratch.iterdir())==[]
