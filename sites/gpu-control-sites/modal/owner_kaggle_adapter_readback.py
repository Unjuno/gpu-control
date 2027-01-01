"""Validate a signed Sites-owned receipt for a fixed Kaggle chunk read.

Only call after the transport authenticates its HMAC, owner and nonce. The
signed Sites receipt is produced from the persisted owner-bound plan, completed
provider claims and an eligible terminal result. The Sites caller may allow a
successful early read while cleanup is unknown; this module does not query D1
or infer cleanup.
"""
import re
import os
import sys
import hashlib

from custom_training_plan import validate_output_paths
from owner_kaggle_chunk_readback import validate_chunk_binding
from canonical_json import canonical_json_bytes


def bounded_chunk_scratch(*, path='/dev/shm', mountinfo='/proc/self/mountinfo',
                          platform=None, statvfs=None):
    """Use only a small kernel-enforced tmpfs, never a large shared root disk."""
    if (platform or sys.platform) != 'linux' or os.path.islink(path) or not os.path.isdir(path):
        return None
    try:
        with open(mountinfo, encoding='utf-8') as stream:
            matches = []
            for line in stream:
                before, separator, after = line.partition(' - ')
                fields, filesystem = before.split(), after.split()
                if separator and len(fields) > 4 and filesystem and fields[4] == path:
                    matches.append(filesystem[0])
        stats = (statvfs or os.statvfs)(path)
        total, available = stats.f_frsize * stats.f_blocks, stats.f_frsize * stats.f_bavail
        if matches != ['tmpfs'] or not 8 * 1024**2 <= total <= 64 * 1024**2 or available < 8 * 1024**2:
            return None
        return path if os.access(path, os.W_OK | os.X_OK) else None
    except (OSError, ValueError, OverflowError):
        return None


def validate_kaggle_chunk_request(owner, tool, args, *, account):
    fields = {'run_id', 'plan_fingerprint', 'approved_plan', 'kaggle_receipt', 'offset', 'max_bytes'}
    if (tool not in {'training_checkpoint', 'training_artifact'} or not isinstance(args, dict) or
            not (set(args) == fields or set(args) == fields | {'kaggle_page'} and args['kaggle_page'] is True)):
        raise ValueError('invalid_kaggle_receipt')
    page = args.get('kaggle_page') is True
    plan, receipt = args['approved_plan'], args['kaggle_receipt']
    if (not isinstance(plan, dict) or not isinstance(receipt, dict) or set(receipt) != {
            'owner', 'run_id', 'fingerprint', 'commit', 'account', 'version', 'accelerator',
            'runner_sha256', 'artifact_paths', 'descriptor'} or
            not isinstance(owner, str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}', owner) is None or
            not isinstance(args['run_id'], str) or re.fullmatch(r'[a-f0-9]{32}', args['run_id']) is None or
            not isinstance(args['plan_fingerprint'], str) or re.fullmatch(r'[a-f0-9]{64}', args['plan_fingerprint']) is None or
            plan.get('run_id') != args['run_id'] or plan.get('provider') != 'kaggle' or
            plan.get('execution_kind') != 'owner_selected_python' or
            not isinstance(plan.get('commit'), str) or re.fullmatch(r'[a-f0-9]{40}', plan['commit']) is None or
            not isinstance(account, str) or plan.get('kaggle_owner') != account or receipt.get('account') != account or
            not isinstance(receipt.get('accelerator'), str) or
            receipt['accelerator'] not in {'NvidiaTeslaT4', 'NvidiaL4', 'NvidiaL4X1'} or
            plan.get('accelerator') != receipt.get('accelerator') or receipt.get('owner') != owner or
            receipt.get('run_id') != args['run_id'] or receipt.get('fingerprint') != args['plan_fingerprint'] or
            receipt.get('commit') != plan['commit'] or type(receipt.get('version')) is not int or receipt['version'] != 1 or
            not isinstance(receipt.get('runner_sha256'), str) or
            re.fullmatch(r'[a-f0-9]{64}', receipt['runner_sha256']) is None):
        raise ValueError('invalid_kaggle_receipt')
    manifest = plan.get('manifest')
    if not isinstance(manifest, dict) or manifest.get('task') not in ('train', 'evaluate'):
        raise ValueError('invalid_kaggle_receipt')
    artifacts = validate_output_paths(manifest.get('outputs'), require_checkpoint=manifest['task'] != 'evaluate')
    if receipt.get('artifact_paths') != artifacts:
        raise ValueError('invalid_kaggle_receipt')
    descriptor = receipt.get('descriptor')
    validate_chunk_binding(owner=account, run_id=args['run_id'], version=receipt['version'],
        artifact_paths=artifacts, descriptor=descriptor, offset=args['offset'], max_bytes=args['max_bytes'],
        internal_page=page)
    if (tool == 'training_checkpoint' and 'filename' not in descriptor or
            tool == 'training_artifact' and 'artifact_id' not in descriptor):
        raise ValueError('invalid_kaggle_receipt')
    return {'operation': 'page' if page else 'chunk', 'owner': account, 'run_id': args['run_id'], 'version': receipt['version'],
            'runner_sha256': receipt['runner_sha256'], 'accelerator': receipt['accelerator'],
            'artifact_paths': artifacts, 'descriptor': descriptor, 'offset': args['offset'], 'max_bytes': args['max_bytes']}


def validate_kaggle_checkpoint_export_request(owner, args, *, account, artifact_repo):
    """Bind a signed owned receipt to a server-selected private destination.

    This validates identity only: caller must independently consume a one-shot
    export grant, enforce compute costs and isolate credentials before sending.
    It is not wired to an adapter endpoint.
    """
    fields={'run_id','plan_fingerprint','approved_plan','kaggle_receipt','export_binding','artifact_repo'}
    if (not isinstance(args, dict) or set(args) != fields or not isinstance(artifact_repo,str) or
            re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}/[A-Za-z0-9][A-Za-z0-9_.-]{0,127}',artifact_repo) is None or
            args['artifact_repo'] != artifact_repo or not isinstance(args['kaggle_receipt'],dict) or
            not isinstance(args['kaggle_receipt'].get('descriptor'),dict)):
        raise ValueError('invalid_export_request')
    descriptor=args['kaggle_receipt']['descriptor']
    size=descriptor.get('size_bytes')
    if type(size) is not int or size<1 or size>1024**3:
        raise ValueError('invalid_export_request')
    read_args={key:args[key] for key in ('run_id','plan_fingerprint','approved_plan','kaggle_receipt')}
    read_args.update(offset=0,max_bytes=min(size,24576))
    validated=validate_kaggle_chunk_request(owner,'training_checkpoint',read_args,account=account)
    plan=args['approved_plan']
    if (plan.get('paid_fallback_allowed') is not False or type(plan.get('provider_max_cost_microusd')) is not int or
            plan['provider_max_cost_microusd'] != 0):
        raise ValueError('invalid_export_request')
    values=['kaggle-checkpoint-export-v1',owner,args['run_id'],args['plan_fingerprint'],plan['commit'],
            artifact_repo,descriptor['sha256'],size]
    expected=hashlib.sha256(canonical_json_bytes(values)).hexdigest()
    if not isinstance(args['export_binding'],str) or args['export_binding'] != expected:
        raise ValueError('invalid_export_request')
    return {**validated,'operation':'checkpoint_export','source_sha':plan['commit'],
            'artifact_repo':artifact_repo,'export_binding':expected}


def validate_kaggle_status_request(owner, args, *, account):
    required = {'run_id', 'plan_fingerprint', 'approved_plan', 'kaggle_status_receipt'}
    release = isinstance(args, dict) and args.get('kaggle_release_check') is True
    if not isinstance(args, dict) or set(args) != (required | {'kaggle_release_check'} if release else required):
        raise ValueError('invalid_kaggle_receipt')
    plan, receipt = args['approved_plan'], args['kaggle_status_receipt']
    if (not isinstance(plan, dict) or not isinstance(receipt, dict) or set(receipt) != {
            'owner', 'run_id', 'fingerprint', 'commit', 'account', 'version', 'accelerator', 'runner_sha256'} or
            not isinstance(owner, str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}', owner) is None or
            not isinstance(args['run_id'], str) or re.fullmatch(r'[a-f0-9]{32}', args['run_id']) is None or
            not isinstance(args['plan_fingerprint'], str) or re.fullmatch(r'[a-f0-9]{64}', args['plan_fingerprint']) is None or
            plan.get('run_id') != args['run_id'] or plan.get('provider') != 'kaggle' or
            plan.get('execution_kind') != 'owner_selected_python' or
            not isinstance(plan.get('commit'), str) or re.fullmatch(r'[a-f0-9]{40}', plan['commit']) is None or
            not isinstance(account, str) or plan.get('kaggle_owner') != account or receipt.get('account') != account or
            not isinstance(receipt.get('accelerator'), str) or
            receipt['accelerator'] not in {'NvidiaTeslaT4', 'NvidiaL4', 'NvidiaL4X1'} or
            plan.get('accelerator') != receipt.get('accelerator') or receipt.get('owner') != owner or
            receipt.get('run_id') != args['run_id'] or receipt.get('fingerprint') != args['plan_fingerprint'] or
            receipt.get('commit') != plan['commit'] or type(receipt.get('version')) is not int or receipt['version'] != 1 or
            not isinstance(receipt.get('runner_sha256'), str) or
            re.fullmatch(r'[a-f0-9]{64}', receipt['runner_sha256']) is None):
        raise ValueError('invalid_kaggle_receipt')
    return {'operation': 'release' if release else 'status', 'owner': account, 'run_id': args['run_id'], 'version': 1,
            'runner_sha256': receipt['runner_sha256'], 'accelerator': receipt['accelerator']}


def validate_kaggle_output_request(owner, args, *, account):
    if (not isinstance(args, dict) or set(args) != {'run_id', 'plan_fingerprint', 'approved_plan', 'kaggle_output_receipt'} or
            not isinstance(args['kaggle_output_receipt'], dict)):
        raise ValueError('invalid_kaggle_receipt')
    receipt = args['kaggle_output_receipt']
    if set(receipt) != {'owner', 'run_id', 'fingerprint', 'commit', 'account', 'version', 'accelerator',
                       'runner_sha256', 'artifact_paths'}:
        raise ValueError('invalid_kaggle_receipt')
    status_receipt = {key:value for key,value in receipt.items() if key != 'artifact_paths'}
    status_args = {key:value for key,value in args.items() if key != 'kaggle_output_receipt'}
    status_args['kaggle_status_receipt'] = status_receipt
    options = validate_kaggle_status_request(owner, status_args, account=account)
    manifest = args['approved_plan'].get('manifest')
    if not isinstance(manifest, dict) or manifest.get('task') not in ('train', 'evaluate'):
        raise ValueError('invalid_kaggle_receipt')
    require_checkpoint = manifest['task'] != 'evaluate'
    if receipt['artifact_paths'] != validate_output_paths(manifest.get('outputs'), require_checkpoint=require_checkpoint):
        raise ValueError('invalid_kaggle_receipt')
    return {**options, 'operation': 'output', 'artifact_paths': receipt['artifact_paths'],
            'require_checkpoint': require_checkpoint}


def validate_kaggle_dataset_recovery_request(owner, args, *, account):
    if not isinstance(args, dict) or set(args) != {'run_id', 'plan_fingerprint', 'approved_plan', 'kaggle_dataset_receipt'}:
        raise ValueError('invalid_kaggle_receipt')
    plan, receipt = args['approved_plan'], args['kaggle_dataset_receipt']
    run_id, fingerprint = args['run_id'], args['plan_fingerprint']
    if (not isinstance(plan, dict) or not isinstance(receipt, dict) or
            set(receipt) != {'owner', 'run_id', 'fingerprint', 'commit', 'account', 'dataset_id', 'source_sha256', 'wheelhouse_sha256'} or
            not isinstance(owner, str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}', owner) is None or
            not isinstance(run_id, str) or re.fullmatch(r'[a-f0-9]{32}', run_id) is None or
            not isinstance(fingerprint, str) or re.fullmatch(r'[a-f0-9]{64}', fingerprint) is None or
            plan.get('run_id') != run_id or plan.get('provider') != 'kaggle' or
            plan.get('execution_kind') != 'owner_selected_python' or plan.get('kaggle_owner') != account or
            not isinstance(plan.get('commit'), str) or re.fullmatch(r'[a-f0-9]{40}', plan['commit']) is None or
            receipt.get('owner') != owner or receipt.get('run_id') != run_id or
            receipt.get('fingerprint') != fingerprint or receipt.get('commit') != plan['commit'] or
            receipt.get('account') != account or receipt.get('dataset_id') != f'{account}/gc-source-{run_id}' or
            any(not isinstance(receipt.get(key), str) or re.fullmatch(r'[a-f0-9]{64}', receipt[key]) is None
                for key in ('source_sha256', 'wheelhouse_sha256'))):
        raise ValueError('invalid_kaggle_receipt')
    return {'operation': 'dataset_discover', 'owner': account, 'run_id': run_id,
            'source_sha256': receipt['source_sha256'], 'wheelhouse_sha256': receipt['wheelhouse_sha256']}
