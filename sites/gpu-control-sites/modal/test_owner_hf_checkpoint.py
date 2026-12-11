import hashlib

import pytest

from owner_hf_source import assemble_owner_hf_inputs_from_modal
from owner_hf_input import verified_owner_hf_input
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
