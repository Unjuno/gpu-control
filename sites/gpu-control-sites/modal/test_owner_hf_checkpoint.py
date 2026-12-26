import hashlib
import base64
import time
from contextlib import contextmanager
import io
import os
from types import SimpleNamespace

import pytest

from owner_hf_source import (assemble_owner_hf_inputs_from_kaggle, assemble_owner_hf_inputs_from_modal,
                             assemble_owner_hf_inputs_from_kaggle_export)
from owner_hf_input import verified_owner_hf_input
from owner_kaggle_chunk_readback import PAGE_BYTES
from test_owner_hf_source import fixture


def make_case(tmp_path):
    repo, wheels, evaluation, stage = fixture(tmp_path)
    source_run = 'd' * 32
    data = b'owner checkpoint'
    digest = hashlib.sha256(data).hexdigest()
    reference = {'run_id':source_run, 'provider':'modal', 'plan_fingerprint':'e'*64,
                 'source_commit':'f'*40, 'size_bytes':len(data), 'sha256':digest}
    evaluation = {**evaluation, 'checkpoint_source':reference}
    source_plan = {'run_id':source_run, 'execution_kind':'owner_selected_python', 'provider':'modal',
                   'commit':'f'*40, 'image_id':'im-12345678'}
    receipt = {'owner':'owner', 'run_id':source_run, 'fingerprint':'e'*64, 'commit':'f'*40,
               'image_id':'im-12345678', 'state':'succeeded', 'cleanup':'confirmed',
               'checkpoint':{'filename':'checkpoint.pt','size_bytes':len(data),'sha256':digest}}
    root = tmp_path / 'outputs'
    folder = root / source_run / 'checkpoint'
    folder.mkdir(parents=True)
    (folder / 'checkpoint.pt').write_bytes(data)
    return {'owner':'owner','objects':repo,'wheelhouse':wheels,'plan':evaluation,'stage_binding':stage,
            'source_plan':source_plan,'source_receipt':receipt,'checkpoint_root':root,
            'reload_output':lambda:None}, data


def test_modal_checkpoint_is_bound_and_copied_into_hf_input(tmp_path):
    args, data = make_case(tmp_path)
    stream, descriptor = assemble_owner_hf_inputs_from_modal(**args)
    try:
        assert descriptor['checkpoint'] == {'size_bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
        with verified_owner_hf_input(stream, descriptor, temporary_parent=tmp_path) as directory:
            assert (directory / 'checkpoint.pt').read_bytes() == data
    finally:
        stream.close()


@pytest.mark.parametrize('field,value', [('owner','other'), ('cleanup','unknown'), ('state','failed'),
    ('fingerprint','0'*64), ('commit','0'*40), ('image_id','im-abcdefgh')])
def test_wrong_receipt_never_opens_checkpoint(tmp_path, field, value):
    args, _ = make_case(tmp_path)
    args['source_receipt'] = {**args['source_receipt'],field:value}
    with pytest.raises(ValueError, match='invalid_checkpoint_binding'):
        assemble_owner_hf_inputs_from_modal(**args)


def test_modified_or_symlinked_checkpoint_is_never_packaged(tmp_path):
    args, data = make_case(tmp_path)
    path = args['checkpoint_root'] / args['source_plan']['run_id'] / 'checkpoint' / 'checkpoint.pt'
    path.write_bytes(b'X' * len(data))
    with pytest.raises(ValueError, match='hf_checkpoint_digest_mismatch'):
        assemble_owner_hf_inputs_from_modal(**args)
    path.unlink()
    path.symlink_to(tmp_path / 'other')
    with pytest.raises(OSError):
        assemble_owner_hf_inputs_from_modal(**args)


def kaggle_case(tmp_path):
    args, _ = make_case(tmp_path)
    data = b'x' * (PAGE_BYTES + 7)
    digest = hashlib.sha256(data).hexdigest()
    reference = {**args['plan']['checkpoint_source'],'provider':'kaggle','size_bytes':len(data),'sha256':digest}
    args['plan'] = {**args['plan'],'checkpoint_source':reference}
    args['source_plan'] = {'run_id':reference['run_id'],'provider':'kaggle','execution_kind':'owner_selected_python',
        'commit':reference['source_commit'],'kaggle_owner':'example','accelerator':'NvidiaTeslaT4',
        'manifest':{'task':'train','outputs':['metrics.json','checkpoint/checkpoint.pt']}}
    args['source_receipt'] = {'owner':'owner','run_id':reference['run_id'],'fingerprint':reference['plan_fingerprint'],
        'commit':reference['source_commit'],'account':'example','version':1,'accelerator':'NvidiaTeslaT4',
        'runner_sha256':'2'*64,'artifact_paths':[],
        'descriptor':{'filename':'checkpoint.pt','size_bytes':len(data),'sha256':digest}}
    calls = []
    def read_page(options):
        calls.append(options['offset'])
        offset, length = options['offset'], options['max_bytes']
        chunk = data[offset:offset+length]
        return {'state':'succeeded','kernel_id':'example/gc-run-'+reference['run_id'],'version':1,
                'runner_sha256':'2'*64,'binding_verified':True,'private':True,
                'chunk':{'offset':offset,'next_offset':offset+len(chunk),'eof':offset+len(chunk)==len(data),
                         'size_bytes':len(data),'sha256':digest,'data':base64.b64encode(chunk).decode(),
                         'integrity':'unverified_until_full_file_sha256_matches'}}
    args.pop('checkpoint_root'); args.pop('reload_output')
    args.update(account='example',read_page=read_page,consume_page_budget=lambda:True,
                temporary_parent=tmp_path,deadline=time.monotonic()+20)
    return args, data, calls


def test_kaggle_pages_are_bound_assembled_and_rehashed_for_hf(tmp_path):
    args, data, calls = kaggle_case(tmp_path)
    stream, descriptor = assemble_owner_hf_inputs_from_kaggle(**args)
    try:
        assert calls == [0, PAGE_BYTES]
        with verified_owner_hf_input(stream, descriptor, temporary_parent=tmp_path) as root:
            assert (root / 'checkpoint.pt').read_bytes() == data
    finally:
        stream.close()


def test_kaggle_checkpoint_rejects_wrong_owner_and_modified_pages(tmp_path):
    args, _, calls = kaggle_case(tmp_path)
    with pytest.raises(ValueError, match='invalid_checkpoint_binding'):
        assemble_owner_hf_inputs_from_kaggle(**{**args,'owner':'other'})
    assert calls == []
    with pytest.raises(ValueError, match='checkpoint_read_budget_unavailable'):
        assemble_owner_hf_inputs_from_kaggle(**{**args,'consume_page_budget':lambda:False})
    assert calls == []
    original = args['read_page']
    def wrong_runner(options):
        return {**original(options), 'runner_sha256':'0'*64}
    with pytest.raises(ValueError, match='checkpoint_readback_invalid'):
        assemble_owner_hf_inputs_from_kaggle(**{**args,'read_page':wrong_runner})
    def modified(options):
        result = original(options)
        result['chunk']['data'] = base64.b64encode(b'z' * options['max_bytes']).decode()
        return result
    with pytest.raises(ValueError, match='checkpoint_digest_mismatch'):
        assemble_owner_hf_inputs_from_kaggle(**{**args,'read_page':modified})
    assert not list(tmp_path.glob('gpu-control-hf-input-*'))


def test_private_hub_export_is_bound_to_kaggle_owner_and_evaluation(tmp_path,monkeypatch):
    from provider_runtime import ProviderSettings
    from provider_runtime.huggingface_artifacts import HuggingFaceArtifactStore
    args,data,_=kaggle_case(tmp_path)
    path=tmp_path/'hub-file'; path.write_bytes(data)
    reference=args['plan']['checkpoint_source']; revision='a'*40
    export={'service':'huggingface_hub','repo_id':'example/private','repo_type':'model',
        'path_in_repo':f"runs/{reference['run_id']}/checkpoint.pt",'revision':revision,
        'sha256':reference['sha256'],'size_bytes':len(data),'run_id':reference['run_id'],
        'source_sha':reference['source_commit'],'private':True}
    seen=[]
    api=SimpleNamespace(repo_info=lambda **kw: (seen.append(('info',kw['token'])) or
        SimpleNamespace(private=True,sha=revision)))
    def download(**kwargs):
        seen.append((kwargs['repo_id'],kwargs['filename'],kwargs['revision'],kwargs['token']))
        return str(path)
    store=HuggingFaceArtifactStore(ProviderSettings(hf_artifact_write_token='write',hf_artifact_read_token='read',
        hf_artifact_repositories=('example/private',)),api=api,downloader=download)
    for key in ('read_page','consume_page_budget'):
        args.pop(key)
    args.update(export_receipt=export,artifact_store=store,max_scratch_bytes=256*1024**2)
    with pytest.raises(ValueError,match='invalid_hf_work_limits'):
        assemble_owner_hf_inputs_from_kaggle_export(**{**args,'max_scratch_bytes':1})
    assert seen==[]
    stream,descriptor=assemble_owner_hf_inputs_from_kaggle_export(**args)
    try:
        with verified_owner_hf_input(stream,descriptor,temporary_parent=tmp_path) as root:
            assert (root/'checkpoint.pt').read_bytes()==data
            stream.close()
            with pytest.raises(ValueError,match='hf_scratch_busy'):
                assemble_owner_hf_inputs_from_kaggle_export(**args)
    finally: stream.close()
    assert seen==[('info','read'),('example/private',export['path_in_repo'],revision,'read'),('info','read')]
    import owner_hf_checkpoint_download
    calls=[]
    @contextmanager
    def isolated(receipt,*,token,temporary_parent,deadline):
        calls.append((receipt,token,temporary_parent,deadline))
        yield io.BytesIO(data)
    monkeypatch.setattr(owner_hf_checkpoint_download,'bounded_checkpoint_download',isolated)
    store._default_checkpoint_downloader=True
    stream,descriptor=assemble_owner_hf_inputs_from_kaggle_export(**args)
    stream.close()
    stream.close()  # closing twice must not affect a later owner's lock
    lock_path=tmp_path/'.owner-hf-checkpoint.lock'
    lock_path.unlink()
    lock_path.symlink_to(tmp_path/'some-other-file')
    with pytest.raises(OSError):
        assemble_owner_hf_inputs_from_kaggle_export(**args)
    lock_path.unlink()
    assert calls==[(export,'read',tmp_path,args['deadline'])]
    store._default_checkpoint_downloader=False
    for read_token in ('','write'):
        restricted=HuggingFaceArtifactStore(ProviderSettings(hf_artifact_write_token='write',
            hf_artifact_read_token=read_token,hf_artifact_repositories=('example/private',)),api=api,downloader=download)
        with pytest.raises(ValueError,match='invalid_checkpoint_reference'):
            assemble_owner_hf_inputs_from_kaggle_export(**{**args,'artifact_store':restricted})
    for field,value in [('run_id','0'*32),('source_sha','0'*40),('sha256','0'*64),
                        ('repo_id','other/private'),('path_in_repo','other/checkpoint.pt'),('private',False)]:
        with pytest.raises((ValueError,RuntimeError)):
            assemble_owner_hf_inputs_from_kaggle_export(**{**args,'export_receipt':{**export,field:value}})
    with pytest.raises(ValueError,match='invalid_checkpoint_binding'):
        assemble_owner_hf_inputs_from_kaggle_export(**{**args,'owner':'other'})
    with pytest.raises(ValueError,match='invalid_hf_work_limits'):
        assemble_owner_hf_inputs_from_kaggle_export(**{**args,'deadline':time.monotonic()-1})
    def slow_download(**kwargs):
        time.sleep(.03)
        return str(path)
    slow=HuggingFaceArtifactStore(ProviderSettings(hf_artifact_read_token='read',
        hf_artifact_repositories=('example/private',)),api=api,downloader=slow_download)
    with pytest.raises(TimeoutError,match='checkpoint_read_deadline_exceeded'):
        assemble_owner_hf_inputs_from_kaggle_export(**{**args,'artifact_store':slow,'deadline':time.monotonic()+.01})
    store.api.repo_info=lambda **kw: SimpleNamespace(private=False,sha=revision)
    with pytest.raises(RuntimeError,match='revision is not exact and private'):
        assemble_owner_hf_inputs_from_kaggle_export(**args)
    store.api.repo_info=lambda **kw: SimpleNamespace(private=True,sha='f'*40)
    with pytest.raises(RuntimeError,match='revision is not exact and private'):
        assemble_owner_hf_inputs_from_kaggle_export(**args)
    store.api.repo_info=lambda **kw: SimpleNamespace(private=True,sha=revision)
    path.write_bytes(b'z'*len(data))
    with pytest.raises(RuntimeError,match='checkpoint_reconciliation_mismatch'):
        assemble_owner_hf_inputs_from_kaggle_export(**args)


def test_failed_download_cleanup_closes_archive_and_keeps_scratch_fenced(tmp_path,monkeypatch):
    import owner_hf_source as module
    args,data,_=kaggle_case(tmp_path)
    for key in ('read_page','consume_page_budget'):
        args.pop(key)
    args.update(export_receipt={'size_bytes':len(data)},artifact_store=object(),max_scratch_bytes=256*1024**2)
    @contextmanager
    def source(**_kwargs):
        yield io.BytesIO(data),{'size_bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
        raise OSError('cleanup failed')
    streams=[]
    original=module.assemble_owner_hf_inputs
    def capture(**kwargs):
        stream,result=original(**kwargs); streams.append(stream); return stream,result
    monkeypatch.setattr(module,'owned_kaggle_hub_checkpoint',source)
    monkeypatch.setattr(module,'assemble_owner_hf_inputs',capture)
    before=len(module._fenced_scratch_fds)
    try:
        with pytest.raises(OSError,match='cleanup failed'):
            module.assemble_owner_hf_inputs_from_kaggle_export(**args)
        assert streams and streams[0].closed
        with pytest.raises(ValueError,match='hf_scratch_busy'):
            module.assemble_owner_hf_inputs_from_kaggle_export(**args)
        assert len(module._fenced_scratch_fds)==before+1
    finally:
        for fd in module._fenced_scratch_fds[before:]: os.close(fd)
        del module._fenced_scratch_fds[before:]
