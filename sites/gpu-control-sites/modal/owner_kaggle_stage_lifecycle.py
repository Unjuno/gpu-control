"""Owner-bound adapter lifecycle for the fixed Kaggle CPU source stage.

The Sites caller authenticates the owner and atomically reserves the plan and
budget before sending this request over its signed adapter channel. This module
never uploads to Kaggle or allocates a GPU. An ambiguous create is never retried.
"""
import re
import time

from custom_training_fetch import valid_source_token
from owner_kaggle_stage_contract import validate_stage_inputs


def _validate_identity(owner, run_id, fingerprint, plan, account):
    if (not isinstance(owner, str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}', owner) is None or
            not isinstance(run_id, str) or re.fullmatch(r'[a-f0-9]{32}', run_id) is None or
            not isinstance(fingerprint, str) or re.fullmatch(r'[a-f0-9]{64}', fingerprint) is None or
            not isinstance(plan, dict) or plan.get('run_id') != run_id or
            plan.get('provider') != 'kaggle' or plan.get('execution_kind') != 'owner_selected_python' or
            plan.get('kaggle_owner') != account or
            plan.get('provider_resource_id') != 'gpu-control-provider-adapter/owner_kaggle_stage' or
            type(plan.get('gpu_count')) is not int or plan['gpu_count'] != 1 or
            type(plan.get('provider_max_cost_microusd')) is not int or plan['provider_max_cost_microusd'] != 0 or
            plan.get('paid_fallback_allowed') is not False or
            type(plan.get('staging_max_cost_microusd')) is not int or
            not 1 <= plan['staging_max_cost_microusd'] <= 1_000_000 or
            type(plan.get('max_cost_microusd')) is not int or
            plan['max_cost_microusd'] != plan['staging_max_cost_microusd']):
        raise ValueError('invalid_kaggle_stage_identity')
    validate_stage_inputs(plan, account, plan.get('accelerator'), None)


def _valid_authorization(auth, owner, run_id, fingerprint, plan, now):
    return (isinstance(auth, dict) and auth.get('owner') == owner and auth.get('run_id') == run_id and
            auth.get('plan_fingerprint') == fingerprint and auth.get('authorized_by') == owner and
            auth.get('authorization_source') in {'site_owner_plan_confirmation', 'chatgpt_mcp_write_confirmation'} and
            auth.get('decision_record_id') == f'training-plan:{run_id}:{fingerprint}' and
            isinstance(auth.get('authorization_id'), str) and re.fullmatch(r'[a-f0-9]{32}', auth['authorization_id']) and
            isinstance(auth.get('authorization_reference'), str) and re.fullmatch(r'[a-f0-9]{64}', auth['authorization_reference']) and
            isinstance(auth.get('control_plane_sha'), str) and re.fullmatch(r'[a-f0-9]{40}', auth['control_plane_sha']) and
            auth['control_plane_sha'] == plan.get('control_plane_sha') and
            auth.get('target_repository') == plan.get('repository') and auth.get('target_sha') == plan.get('commit') and
            isinstance(auth.get('image_digest'), str) and len(auth['image_digest']) <= 256 and
            auth['image_digest'] == plan.get('image_digest') and auth.get('provider') == plan['provider'] and
            auth.get('provider_resource_id') == plan['provider_resource_id'] and
            type(auth.get('gpu_count')) is int and auth['gpu_count'] == plan['gpu_count'] and
            type(auth.get('runtime_seconds')) is int and auth['runtime_seconds'] == plan['runtime_seconds'] and
            type(auth.get('max_cost_microusd')) is int and auth['max_cost_microusd'] == plan['max_cost_microusd'] and
            type(auth.get('authorized_at')) is int and auth['authorized_at'] <= now and
            type(auth.get('expires_at')) is int and now < auth['expires_at'] <= now + 900)


def reject_owner_kaggle_stage_image(store, owner, args, *, account, reason='OWNER_KAGGLE_STAGE_IMAGE_MISMATCH'):
    """Fence this exact run before reporting a pre-create rejection."""
    if reason not in {'OWNER_KAGGLE_STAGE_IMAGE_MISMATCH', 'OWNER_KAGGLE_PIPELINE_NOT_READY'}:
        raise ValueError('invalid_kaggle_stage_rejection')
    run_id, fingerprint, plan = args.get('run_id'), args.get('plan_fingerprint'), args.get('plan')
    _validate_identity(owner, run_id, fingerprint, plan, account)
    key = 'owner-kaggle-stage:' + run_id
    rejected = {'owner': owner, 'fingerprint': fingerprint, 'plan': plan,
                'stage_rejection': reason}
    if store.put(key, rejected, skip_if_exists=True) is True or store.get(key) == rejected:
        return {'state': 'blocked', 'reason': rejected['stage_rejection']}
    # A stage may already have been claimed. Never certify no allocation.
    return {'state': 'uncertain'}


def dispatch_owner_kaggle_stage(store, backend, owner, tool, args, *, account, admission_enabled, now=None):
    if tool not in {'training_submit', 'training_status'} or not isinstance(args, dict):
        raise ValueError('invalid_kaggle_stage_action')
    now = int(time.time()) if now is None else now
    run_id, fingerprint = args.get('run_id'), args.get('plan_fingerprint')
    plan = args.get('plan') if tool == 'training_submit' else args.get('approved_plan')
    _validate_identity(owner, run_id, fingerprint, plan, account)
    key = 'owner-kaggle-stage:' + run_id
    identity = {'owner': owner, 'fingerprint': fingerprint, 'plan': plan}
    if tool == 'training_submit':
        if admission_enabled is not True:
            return {'state': 'blocked', 'reason': 'TRAINING_ADMISSION_DISABLED'}
        token = args.get('source_token')
        if token is not None and not valid_source_token(token):
            return {'state': 'blocked', 'reason': 'TRAINING_SOURCE_TOKEN_INVALID'}
        auth = args.get('authorization')
        if not _valid_authorization(auth, owner, run_id, fingerprint, plan, now) or args.get('authorization_expires_at') != auth['expires_at']:
            return {'state': 'blocked', 'reason': 'TRAINING_AUTHORIZATION_EXPIRED'}
        # Record the owner, immutable plan and one-shot fact before create.
        # No token or authorization reference is stored with the record.
        def claim():
            return store.put(key, identity, skip_if_exists=True) is True
        result = backend.start(plan, account, plan['accelerator'], token, claim)
        existing = store.get(key)
        if existing != identity:
            raise ValueError('kaggle_stage_identity_mismatch')
        return result
    existing = store.get(key)
    for reason in ('OWNER_KAGGLE_STAGE_IMAGE_MISMATCH', 'OWNER_KAGGLE_PIPELINE_NOT_READY'):
        if existing == {**identity, 'stage_rejection': reason}:
            return {'state': 'blocked', 'reason': reason}
    if existing is not None and existing != identity:
        raise ValueError('kaggle_stage_identity_mismatch')
    # A signed, D1-derived status request can recover an expired adapter
    # record, but can only inspect the deterministic stage; it never creates.
    result = backend.inspect(plan, account, plan['accelerator'])
    if result.get('state') == 'ready':
        return {'state': 'staging', 'phase': 'source_ready', 'stage_binding': result['binding'],
                'dataset_upload_ready': False,
                **({'stage_stop':result['stage_stop']} if 'stage_stop' in result else {})}
    if result.get('state') == 'failed':
        return {'state': 'uncertain', 'phase': 'source_failed', 'cleanup': 'pending'}
    return {key: result[key] for key in ('state', 'phase', 'cleanup') if key in result}
