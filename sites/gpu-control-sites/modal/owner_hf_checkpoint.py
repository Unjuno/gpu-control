"""Bind a saved Modal checkpoint to an owner-selected HF evaluation input.

The caller must authenticate the owner, verify the signed Sites channel and
obtain both plans and the terminal receipt from the owner's durable ledger.
This module does not authorize a provider call or establish workload isolation.
"""
from contextlib import contextmanager
import os
import re
import stat

from custom_training_backend import _open_owned_file


@contextmanager
def owned_modal_checkpoint(*, owner, evaluation_plan, source_plan, source_receipt, checkpoint_root, reload_output):
    reference = evaluation_plan.get('checkpoint_source') if isinstance(evaluation_plan, dict) else None
    if (not isinstance(owner, str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}', owner) is None or
            not isinstance(evaluation_plan, dict) or evaluation_plan.get('provider') != 'huggingface_space' or
            evaluation_plan.get('execution_kind') != 'owner_selected_python' or
            not isinstance(reference, dict) or set(reference) != {'run_id','provider','plan_fingerprint',
                'source_commit','size_bytes','sha256'} or reference['provider'] != 'modal' or
            not isinstance(reference['run_id'], str) or re.fullmatch(r'[a-f0-9]{32}', reference['run_id']) is None or
            not isinstance(reference['plan_fingerprint'], str) or re.fullmatch(r'[a-f0-9]{64}', reference['plan_fingerprint']) is None or
            not isinstance(reference['source_commit'], str) or re.fullmatch(r'[a-f0-9]{40}', reference['source_commit']) is None or
            type(reference['size_bytes']) is not int or not 1 <= reference['size_bytes'] <= 1024**3 or
            not isinstance(reference['sha256'], str) or re.fullmatch(r'[a-f0-9]{64}', reference['sha256']) is None or
            not isinstance(source_plan, dict) or source_plan.get('provider') != 'modal' or
            source_plan.get('execution_kind') != 'owner_selected_python' or
            source_plan.get('run_id') != reference['run_id'] or source_plan.get('commit') != reference['source_commit'] or
            not isinstance(source_plan.get('image_id'), str) or re.fullmatch(r'im-[A-Za-z0-9]{8,128}', source_plan['image_id']) is None or
            not isinstance(source_receipt, dict) or source_receipt.get('owner') != owner or
            source_receipt.get('run_id') != reference['run_id'] or
            source_receipt.get('fingerprint') != reference['plan_fingerprint'] or
            source_receipt.get('commit') != reference['source_commit'] or
            source_receipt.get('image_id') != source_plan['image_id'] or
            source_receipt.get('state') != 'succeeded' or source_receipt.get('cleanup') != 'confirmed' or
            source_receipt.get('checkpoint') != {'filename':'checkpoint.pt', 'size_bytes':reference['size_bytes'],
                                                  'sha256':reference['sha256']} or
            not callable(reload_output)):
        raise ValueError('invalid_checkpoint_binding')
    reload_output()
    fd = _open_owned_file(checkpoint_root, [reference['run_id'], 'checkpoint', 'checkpoint.pt'])
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size != reference['size_bytes']:
            raise ValueError('checkpoint_manifest_mismatch')
        # Consumers must rehash the full stream before using it. File identity
        # and size alone do not prove that the content is unchanged.
        yield stream, {'size_bytes':reference['size_bytes'], 'sha256':reference['sha256']}
