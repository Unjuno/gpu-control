"""Inspect one owner-bound checkpoint sender without creating or stopping it.

Internal primitive: the caller must authenticate the owner, load the durable
send claim and use a trusted lookup scoped to the deployed Modal app and its
environment. A missing name or failed lookup never proves non-creation.
"""
import hashlib
import re


def export_sender_identity(owner, run_id, fingerprint, binding):
    if (not isinstance(owner, str) or not owner or len(owner.encode('utf-8')) > 256 or
            not isinstance(run_id, str) or re.fullmatch(r'[a-f0-9]{32}', run_id) is None or
            not isinstance(fingerprint, str) or re.fullmatch(r'[a-f0-9]{64}', fingerprint) is None or
            not isinstance(binding, str) or re.fullmatch(r'[a-f0-9]{64}', binding) is None):
        raise ValueError('invalid_export_sender_identity')
    return {'name':f'owner-kaggle-export-{run_id}', 'tags':{
        'gpu-control-operation':'kaggle_checkpoint_export', 'gpu-control-run':run_id,
        'gpu-control-owner-sha256':hashlib.sha256(owner.encode('utf-8')).hexdigest(),
        'gpu-control-plan':fingerprint, 'gpu-control-binding':binding}}


def inspect_export_sender(*, owner, run_id, fingerprint, binding, lookup, expected_sandbox_id=None):
    identity = export_sender_identity(owner, run_id, fingerprint, binding)
    if (not callable(lookup) or expected_sandbox_id is not None and
            (not isinstance(expected_sandbox_id, str) or
             re.fullmatch(r'sb-[A-Za-z0-9]{8,128}', expected_sandbox_id) is None)):
        raise ValueError('invalid_export_sender_identity')
    uncertain = {'state':'uncertain', 'cleanup':'unknown'}
    try:
        # The deployment injects lookup(name) using from_name(...,
        # include_terminated=True) for one fixed app/environment.
        sandbox = lookup(identity['name'])
        if sandbox is None:
            return uncertain
        sandbox_id = sandbox.object_id
        tags = sandbox.get_tags()
        if (not isinstance(sandbox_id, str) or re.fullmatch(r'sb-[A-Za-z0-9]{8,128}', sandbox_id) is None or
                expected_sandbox_id is not None and expected_sandbox_id != sandbox_id or
                not isinstance(tags, dict) or any(tags.get(k) != v for k, v in identity['tags'].items())):
            return uncertain
        status = sandbox.poll()
        final_tags = sandbox.get_tags()
        if (sandbox.object_id != sandbox_id or not isinstance(final_tags, dict) or
                any(final_tags.get(k) != v for k, v in identity['tags'].items())):
            return uncertain
        if status is None:
            return {'state':'running', 'sandbox_id':sandbox_id, 'cleanup':'unknown'}
        if type(status) is int:
            return {'state':'stopped', 'sandbox_id':sandbox_id, 'exit_code':status, 'cleanup':'unknown'}
        return uncertain
    except Exception:
        return uncertain
