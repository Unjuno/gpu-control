"""One-shot preparation of the verified RunPod source and wheel metadata.

The signed Sites caller must claim the operation against the stopped source
receipt and its already-reserved CPU budget. This stage does not execute code,
upload source, or contact RunPod.
"""
import re
import time

from custom_training_backend import CustomTrainingBackend
from owner_hf_plan_binding import validate_owner_hf_plan_binding
from owner_runpod_continuation import valid_continuation


def dispatch_owner_runpod_describe(store,backend,owner,tool,args,*,admission_enabled,image_id,now=None):
    if tool not in ('training_submit','training_status') or not isinstance(args,dict):
        raise ValueError('invalid_runpod_describe_action')
    now=int(time.time()) if now is None else now
    plan=args.get('plan') if tool=='training_submit' else args.get('approved_plan')
    run,fingerprint=args.get('run_id'),args.get('plan_fingerprint')
    saved=args.get('saved_plan_json')
    validate_owner_hf_plan_binding(owner,fingerprint,saved,plan)
    ticket=args.get('runpod_describe_ticket')
    if (run!=plan['run_id'] or plan.get('provider')!='runpod_gpu' or plan.get('execution_kind')!='owner_selected_python' or
            not isinstance(ticket,dict) or set(ticket)!={'stage_binding','source_sandbox_id'} or
            not isinstance(ticket['source_sandbox_id'],str) or
            re.fullmatch(r'sb-[A-Za-z0-9]{8,128}',ticket['source_sandbox_id']) is None or
            not CustomTrainingBackend.valid_runpod_stage_binding(ticket['stage_binding'],plan)):
        raise ValueError('invalid_runpod_describe_identity')
    request={'mode':'describe','owner':owner,'plan_fingerprint':fingerprint,'saved_plan_json':saved,
             'plan':plan,'stage_binding':ticket['stage_binding']}
    identity={'owner':owner,'fingerprint':fingerprint,'plan':plan,'ticket':ticket}
    key='owner-runpod-describe:'+run
    if tool=='training_submit':
        if admission_enabled is not True:
            return {'state':'blocked','reason':'OWNER_RUNPOD_SOURCE_ADMISSION_DISABLED'}
        auth=args.get('authorization')
        if (not valid_continuation(auth,owner,run,fingerprint,plan,args.get('authorization_dispatch_at'),now) or
                args.get('authorization_expires_at')!=auth['expires_at']):
            return {'state':'blocked','reason':'TRAINING_AUTHORIZATION_EXPIRED'}
        if (not isinstance(image_id,str) or re.fullmatch(r'im-[A-Za-z0-9]{8,128}',image_id) is None or
                image_id!=plan.get('staging_image_id') or
                args.get('staging_budget_reservation')!={'run_id':run,'plan_fingerprint':fingerprint,
                  'source':'owner_selected_training','reserved_microusd':plan.get('estimated_staging_cost_microusd')}):
            return {'state':'blocked','reason':'OWNER_RUNPOD_SOURCE_BUDGET_UNVERIFIED'}
        def claim(): return store.put(key,identity,skip_if_exists=True) is True
        result=backend.start(request,claim=claim)
        if store.get(key)!=identity: raise ValueError('runpod_describe_identity_mismatch')
        return result
    existing=store.get(key)
    if existing is not None and existing!=identity: raise ValueError('runpod_describe_identity_mismatch')
    result=backend.inspect(request)
    if result.get('state')=='described':
        return {'state':'staging','phase':'inputs_described','input_metadata':result['metadata'],'stage_stop':result['stage_stop']}
    return {key:result[key] for key in ('state','phase','cleanup') if key in result}
