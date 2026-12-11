import hashlib
import base64
import time

import pytest

from owner_hf_source import assemble_owner_hf_inputs_from_kaggle, assemble_owner_hf_inputs_from_modal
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
