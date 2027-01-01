"""Bind a saved Modal checkpoint to an owner-selected HF evaluation input.

The caller must authenticate the owner, verify the signed Sites channel and
obtain both plans and the terminal receipt from the owner's durable ledger.
This module does not authorize a provider call or establish workload isolation.
"""
from contextlib import contextmanager
import base64
import hashlib
import os
import re
import stat
import tempfile
import time

from custom_training_backend import _open_owned_file
from owner_kaggle_adapter_readback import validate_kaggle_chunk_request
from owner_kaggle_chunk_readback import PAGE_BYTES
from owner_kaggle_readback_runner import _valid_chunk_result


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


@contextmanager
def owned_kaggle_checkpoint(*, owner, evaluation_plan, source_plan, source_receipt,
                            account, read_page, consume_page_budget, temporary_parent, deadline):
    """Reassemble exact private Kaggle pages inside caller-enforced scratch bounds.

    The caller authenticates the Sites receipt, supplies a read-only isolated
    page worker which verifies the exact private runner, a durable call budget,
    hard deadline and quota-limited private filesystem. No retries occur here.
    """
    reference = evaluation_plan.get('checkpoint_source') if isinstance(evaluation_plan, dict) else None
    if (not isinstance(evaluation_plan, dict) or evaluation_plan.get('provider') != 'huggingface_space' or
            evaluation_plan.get('execution_kind') != 'owner_selected_python' or not isinstance(reference, dict) or
            set(reference) != {'run_id','provider','plan_fingerprint','source_commit','size_bytes','sha256'} or
            reference.get('provider') != 'kaggle' or not isinstance(source_receipt, dict) or
            source_receipt.get('owner') != owner or source_receipt.get('run_id') != reference.get('run_id') or
            source_receipt.get('fingerprint') != reference.get('plan_fingerprint') or
            source_receipt.get('commit') != reference.get('source_commit') or
            source_receipt.get('descriptor') != {'filename':'checkpoint.pt',
                'size_bytes':reference.get('size_bytes'), 'sha256':reference.get('sha256')} or
            not callable(read_page) or not callable(consume_page_budget) or
            temporary_parent is None or not isinstance(deadline, (int, float)) or isinstance(deadline, bool) or
            not time.monotonic() < deadline < time.monotonic() + 3601):
        raise ValueError('invalid_checkpoint_binding')
    size = reference.get('size_bytes')
    if type(size) is not int or not 1 <= size <= 1024**3:
        raise ValueError('invalid_checkpoint_binding')
    args = {'run_id':reference['run_id'], 'plan_fingerprint':reference['plan_fingerprint'],
            'approved_plan':source_plan, 'kaggle_receipt':source_receipt,
            'offset':0, 'max_bytes':min(PAGE_BYTES, size), 'kaggle_page':True}
    options = validate_kaggle_chunk_request(owner, 'training_checkpoint', args, account=account)
    digest = hashlib.sha256()
    with tempfile.TemporaryFile(mode='w+b', dir=temporary_parent) as output:
        for offset in range(0, size, PAGE_BYTES):
            if time.monotonic() >= deadline:
                raise ValueError('checkpoint_deadline_exceeded')
            length = min(PAGE_BYTES, size - offset)
            try:
                reserved = consume_page_budget()
            except Exception:
                raise ValueError('checkpoint_read_budget_unavailable') from None
            if reserved is not True:
                raise ValueError('checkpoint_read_budget_unavailable')
            try:
                value = read_page({**options, 'offset':offset, 'max_bytes':length})
            except Exception:
                raise ValueError('checkpoint_readback_unavailable') from None
            if not _valid_chunk_result(value, owner=account, run_id=reference['run_id'], version=options['version'],
                    runner_sha256=options['runner_sha256'], descriptor=source_receipt['descriptor'],
                    offset=offset, max_bytes=length):
                raise ValueError('checkpoint_readback_invalid')
            data = base64.b64decode(value['chunk']['data'], validate=True)
            digest.update(data)
            output.write(data)
        if time.monotonic() >= deadline or digest.hexdigest() != reference['sha256']:
            raise ValueError('checkpoint_digest_mismatch')
        output.seek(0)
        yield output, {'size_bytes':size, 'sha256':reference['sha256']}


@contextmanager
def owned_kaggle_hub_checkpoint(*, owner, evaluation_plan, source_plan, source_receipt,
                                account, export_receipt, artifact_store, deadline, temporary_parent):
    """Read an exact owned Kaggle checkpoint already exported to private Hub.

    Both receipts must be loaded from the authenticated owner's durable run;
    an agent must not choose the Hub reference or repository. The caller must
    isolate credentials and enforce the download deadline and storage quota.
    """
    reference=evaluation_plan.get('checkpoint_source') if isinstance(evaluation_plan,dict) else None
    if (not isinstance(evaluation_plan,dict) or evaluation_plan.get('provider')!='huggingface_space' or
            evaluation_plan.get('execution_kind')!='owner_selected_python' or not isinstance(reference,dict) or
            set(reference)!={'run_id','provider','plan_fingerprint','source_commit','size_bytes','sha256'} or
            reference.get('provider')!='kaggle' or not isinstance(source_receipt,dict) or
            source_receipt.get('owner')!=owner or source_receipt.get('run_id')!=reference.get('run_id') or
            source_receipt.get('fingerprint')!=reference.get('plan_fingerprint') or
            source_receipt.get('commit')!=reference.get('source_commit') or
            source_receipt.get('descriptor')!={'filename':'checkpoint.pt','size_bytes':reference.get('size_bytes'),
                                                'sha256':reference.get('sha256')} or
            not isinstance(export_receipt,dict) or export_receipt.get('run_id')!=reference.get('run_id') or
            export_receipt.get('source_sha')!=reference.get('source_commit') or
            export_receipt.get('size_bytes')!=reference.get('size_bytes') or
            export_receipt.get('sha256')!=reference.get('sha256') or
            not callable(getattr(artifact_store,'open_verified_checkpoint',None))):
        raise ValueError('invalid_checkpoint_binding')
    size=reference.get('size_bytes')
    if type(size) is not int or not 1 <= size <= 1024**3:
        raise ValueError('invalid_checkpoint_binding')
    args={'run_id':reference['run_id'],'plan_fingerprint':reference['plan_fingerprint'],
          'approved_plan':source_plan,'kaggle_receipt':source_receipt,'offset':0,
          'max_bytes':min(PAGE_BYTES,size),'kaggle_page':True}
    validate_kaggle_chunk_request(owner,'training_checkpoint',args,account=account)
    with artifact_store.open_verified_checkpoint(export_receipt,deadline=deadline,temporary_parent=temporary_parent) as stream:
        yield stream, {'size_bytes':size,'sha256':reference['sha256']}
