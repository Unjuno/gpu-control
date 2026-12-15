"""Inspect one owner-bound checkpoint sender without creating or stopping it.

Internal primitive: the caller must authenticate the owner, load the durable
send claim and use a trusted lookup scoped to the deployed Modal app and its
environment. A missing name or failed lookup never proves non-creation.
"""
import hashlib
import json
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


def reconcile_export_sender(*, owner, run_id, fingerprint, binding, lookup, artifact_repo,
                            source_sha, descriptor, expected_sandbox_id):
    """Accept only a stopped, exact tagged sender's bounded verified receipt."""
    uncertain = {'state': 'uncertain', 'cleanup': 'unknown'}
    if (not isinstance(artifact_repo, str) or
            re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}/[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', artifact_repo) is None or
            not isinstance(source_sha, str) or re.fullmatch(r'[a-f0-9]{40}', source_sha) is None or
            not isinstance(descriptor, dict) or set(descriptor) != {'filename','size_bytes','sha256'} or
            descriptor.get('filename') != 'checkpoint.pt' or type(descriptor.get('size_bytes')) is not int or
            not 1 <= descriptor['size_bytes'] <= 1024**3 or not isinstance(descriptor.get('sha256'), str) or
            re.fullmatch(r'[a-f0-9]{64}', descriptor['sha256']) is None):
        raise ValueError('invalid_export_binding')
    state = inspect_export_sender(owner=owner, run_id=run_id, fingerprint=fingerprint, binding=binding,
                                  lookup=lookup, expected_sandbox_id=expected_sandbox_id)
    if state.get('state') != 'stopped' or state.get('exit_code') != 0:
        return uncertain
    identity = export_sender_identity(owner, run_id, fingerprint, binding)
    try:
        sandbox = lookup(identity['name'])
        code = sandbox.poll()
        if (sandbox.object_id != expected_sandbox_id or type(code) is not int or code != 0 or
                any(sandbox.get_tags().get(k) != v for k, v in identity['tags'].items())):
            return uncertain
        chunks, size = [], 0
        for chunk in sandbox.stdout:
            if not isinstance(chunk, str): return uncertain
            size += len(chunk.encode('utf-8'))
            if size > 4096: return uncertain
            chunks.append(chunk)
        result = json.loads(''.join(chunks))
        receipt = result.get('receipt') if isinstance(result, dict) and set(result) == {'state','receipt'} and result['state'] == 'exported' else None
        fields = {'service','repo_id','repo_type','path_in_repo','revision','sha256','size_bytes','run_id','source_sha','private'}
        final_code = sandbox.poll()
        if (not isinstance(receipt, dict) or set(receipt) != fields or
                receipt['service'] != 'huggingface_hub' or receipt['repo_id'] != artifact_repo or
                receipt['repo_type'] != 'model' or receipt['path_in_repo'] != f'runs/{run_id}/checkpoint.pt' or
                receipt['run_id'] != run_id or receipt['source_sha'] != source_sha or receipt['private'] is not True or
                receipt['sha256'] != descriptor['sha256'] or type(receipt['size_bytes']) is not int or
                receipt['size_bytes'] != descriptor['size_bytes'] or not isinstance(receipt['revision'], str) or
                re.fullmatch(r'[a-f0-9]{40}', receipt['revision']) is None or
                sandbox.object_id != expected_sandbox_id or type(final_code) is not int or final_code != 0 or
                any(sandbox.get_tags().get(k) != v for k, v in identity['tags'].items())):
            return uncertain
        return {'state':'verified','receipt':receipt,'sandbox_id':expected_sandbox_id,'cleanup':'unknown'}
    except Exception:
        return uncertain
