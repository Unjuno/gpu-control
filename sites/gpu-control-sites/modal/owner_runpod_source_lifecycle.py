"""Owner-bound source-stage dispatch for the private signed adapter channel.

The caller must have atomically reserved the D1 owner authorization and CPU
budget before forwarding its attestation. No GPU or RunPod job is created here.
"""
import re
import time

from custom_training_fetch import valid_source_token
from owner_kaggle_stage_lifecycle import _valid_authorization
from owner_runpod_source_contract import validate_request


def dispatch_owner_runpod_source(store, backend, owner, tool, args, *, admission_enabled, image_id, now=None):
    if tool not in {'training_submit', 'training_status'} or not isinstance(args, dict):
        raise ValueError('invalid_runpod_source_action')
    now = int(time.time()) if now is None else now
    plan = args.get('plan') if tool == 'training_submit' else args.get('approved_plan')
    run, fingerprint = args.get('run_id'), args.get('plan_fingerprint')
    request = {'owner':owner, 'plan_fingerprint':fingerprint, 'saved_plan_json':args.get('saved_plan_json'), 'plan':plan}
    validate_request(request)
    if (run != plan['run_id'] or plan.get('gpu_count') != 1 or type(plan.get('gpu_count')) is not int or
            plan.get('paid') is not True or plan.get('paid_fallback_allowed') is not False or
            not isinstance(plan.get('provider_resource_id'), str) or
            re.fullmatch(r'[A-Za-z0-9_-]{4,128}', plan['provider_resource_id']) is None or
            not isinstance(plan.get('control_plane_sha'), str) or
            re.fullmatch(r'[a-f0-9]{40}', plan['control_plane_sha']) is None):
        raise ValueError('invalid_runpod_source_identity')
    identity = {'owner':owner, 'fingerprint':fingerprint, 'plan':plan}
    key = 'owner-runpod-source:' + run
    rejected = {**identity, 'stage_rejection':'OWNER_RUNPOD_SOURCE_ADMISSION_DISABLED'}
    if tool == 'training_submit':
        if admission_enabled is not True:
            # Fence the same one-shot key used by source creation. Only the
            # winner can assert that no sandbox was allocated for this run.
            if store.put(key, rejected, skip_if_exists=True) is True or store.get(key) == rejected:
                return {'state':'blocked', 'reason':rejected['stage_rejection']}
            return {'state':'uncertain'}
        auth, token = args.get('authorization'), args.get('source_token')
        if token is not None and not valid_source_token(token):
            return {'state':'blocked', 'reason':'TRAINING_SOURCE_TOKEN_INVALID'}
        if not _valid_authorization(auth, owner, run, fingerprint, plan, now) or args.get('authorization_expires_at') != auth['expires_at']:
            return {'state':'blocked', 'reason':'TRAINING_AUTHORIZATION_EXPIRED'}
        rate, cost, maximum = plan.get('staging_hourly_microusd'), plan.get('estimated_staging_cost_microusd'), plan.get('max_cost_microusd')
        gpu_estimate, total = plan.get('estimated_provider_cost_microusd'), plan.get('estimated_total_compute_microusd')
        if (not isinstance(image_id, str) or re.fullmatch(r'im-[A-Za-z0-9]{8,128}',image_id) is None or
                image_id != plan.get('staging_image_id') or type(rate) is not int or not 1 <= rate <= 1_000_000_000 or
                plan.get('staging_max_seconds') != 1800 or type(plan.get('staging_max_seconds')) is not int or
                type(cost) is not int or cost != (rate * 1800 + 3239) // 3240 or
                type(gpu_estimate) is not int or gpu_estimate < 1 or type(total) is not int or total != cost + gpu_estimate or
                type(maximum) is not int or not total <= maximum <= 1_000_000 or
                type(plan.get('staging_quote_expires_at')) is not int or plan['staging_quote_expires_at'] <= now or
                type(plan.get('quote_expires_at')) is not int or plan['quote_expires_at'] <= now or
                args.get('staging_budget_reservation') != {'run_id':run,'plan_fingerprint':fingerprint,
                    'source':'owner_selected_training','reserved_microusd':cost}):
            return {'state':'blocked', 'reason':'OWNER_RUNPOD_SOURCE_BUDGET_UNVERIFIED'}
        def claim():
            return store.put(key, identity, skip_if_exists=True) is True
        result = backend.start_source(request, claim=claim, source_token=token)
        if store.get(key) != identity:
            raise ValueError('runpod_source_identity_mismatch')
        return result
    existing = store.get(key)
    if existing == rejected:
        return {'state':'blocked', 'reason':rejected['stage_rejection']}
    if existing is not None and existing != identity:
        raise ValueError('runpod_source_identity_mismatch')
    # Recover a terminal source failure from an immutable, owner-specific
    # no-send receipt even after sandbox logs have expired.
    stopped_key = 'owner-runpod-source-size-limit:' + run
    stopped = {'owner':owner, 'fingerprint':fingerprint}
    receipt = {'state':'blocked', 'reason':'RUNPOD_DEPENDENCY_SIZE_EXCEEDED'}
    prior = store.get(stopped_key)
    if prior is not None:
        return receipt if prior == stopped and existing == identity else {'state':'uncertain'}
    result = backend.inspect_source(request)
    if result == receipt:
        if existing == identity and (store.put(stopped_key, stopped, skip_if_exists=True) is True
                                     or store.get(stopped_key) == stopped):
            return receipt
        return {'state':'uncertain'}
    if result.get('state') == 'source_ready':
        return {'state':'staging', 'phase':'source_ready', 'stage_binding':result['binding'],
                'stage_stop':result['stage_stop']}
    return {name:result[name] for name in ('state','phase','cleanup') if name in result}
