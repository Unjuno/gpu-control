"""One-shot transfer of verified inputs using a per-run staging credential.

Only the signed Sites control plane may call this after its D1 claims and CPU
budget reservation. The key is never written to the adapter journal.
"""
import base64
import hashlib
import re
import time

from canonical_json import canonical_json_bytes
from custom_training_backend import CustomTrainingBackend
from owner_hf_plan_binding import validate_owner_hf_plan_binding
from owner_runpod_continuation import valid_continuation


def dispatch_owner_runpod_upload(store,backend,owner,tool,args,*,admission_enabled,image_id,secret_factory,now=None):
    if tool not in ('training_submit','training_status') or not isinstance(args,dict):
        raise ValueError('invalid_runpod_upload_action')
    now=int(time.time()) if now is None else now
    plan=args.get('plan') if tool=='training_submit' else args.get('approved_plan')
    run,fingerprint=args.get('run_id'),args.get('plan_fingerprint')
    saved=args.get('saved_plan_json')
    validate_owner_hf_plan_binding(owner,fingerprint,saved,plan)
    ticket=args.get('runpod_upload_ticket')
    if (run!=plan['run_id'] or plan.get('provider')!='runpod_gpu' or plan.get('execution_kind')!='owner_selected_python' or
            not isinstance(ticket,dict) or set(ticket)!={'stage_binding','worker_plan','worker_fingerprint'} or
            not CustomTrainingBackend.valid_runpod_stage_binding(ticket['stage_binding'],plan) or
            not isinstance(ticket['worker_plan'],dict) or not isinstance(ticket['worker_fingerprint'],str) or
            re.fullmatch(r'[a-f0-9]{64}',ticket['worker_fingerprint']) is None or
            hashlib.sha256(canonical_json_bytes(ticket['worker_plan'])).hexdigest()!=ticket['worker_fingerprint'] or
            ticket['worker_plan'].get('run_id')!=run or ticket['worker_plan'].get('commit')!=plan['commit'] or
            ticket['worker_plan'].get('repository')!=plan['repository'] or
            ticket['worker_plan'].get('owner_binding_sha256')!=hashlib.sha256(owner.encode()).hexdigest()):
        raise ValueError('invalid_runpod_upload_identity')
    request={'mode':'upload','owner':owner,'plan_fingerprint':fingerprint,'saved_plan_json':saved,
             'plan':plan,'stage_binding':ticket['stage_binding'],'worker_plan':ticket['worker_plan'],
             'worker_fingerprint':ticket['worker_fingerprint']}
    identity={'owner':owner,'fingerprint':fingerprint,'plan':plan,'ticket':ticket}
    key='owner-runpod-upload:'+run
    if tool=='training_submit':
        if admission_enabled is not True:
            return {'state':'blocked','reason':'OWNER_RUNPOD_SOURCE_ADMISSION_DISABLED'}
        auth=args.get('authorization')
        if (not valid_continuation(auth,owner,run,fingerprint,plan,args.get('authorization_dispatch_at'),now) or
                args.get('authorization_expires_at')!=auth['expires_at']):
            return {'state':'blocked','reason':'TRAINING_AUTHORIZATION_EXPIRED'}
        if (not isinstance(image_id,str) or re.fullmatch(r'im-[A-Za-z0-9]{8,128}',image_id) is None or
                image_id!=plan.get('staging_image_id') or not callable(secret_factory) or
                args.get('staging_budget_reservation')!={'run_id':run,'plan_fingerprint':fingerprint,
                  'source':'owner_selected_training','reserved_microusd':plan.get('estimated_staging_cost_microusd')}):
            return {'state':'blocked','reason':'OWNER_RUNPOD_SOURCE_BUDGET_UNVERIFIED'}
        key_b64=args.get('runpod_stage_key_b64')
        try:
            if not isinstance(key_b64,str) or len(base64.b64decode(key_b64,validate=True))!=32:
                raise ValueError()
        except (ValueError,TypeError):
            raise ValueError('invalid_runpod_upload_key') from None
        secret=secret_factory({'GPU_CONTROL_RUNPOD_STAGE_KEY_B64':key_b64})
        def claim(): return store.put(key,identity,skip_if_exists=True) is True
        result=backend.start(request,claim=claim,stage_secret=secret)
        if store.get(key)!=identity: raise ValueError('runpod_upload_identity_mismatch')
        return result
    existing=store.get(key)
    if existing is not None and existing!=identity: raise ValueError('runpod_upload_identity_mismatch')
    result=backend.inspect(request)
    if result.get('state')=='staged':
        return {'state':'staging','phase':'inputs_uploaded','input_metadata':{'commit':plan['commit'],
          'source_sha256':result['source_sha256'],'wheelhouse_sha256':result['wheelhouse_sha256']},'stage_stop':result['stage_stop']}
    return {key:result[key] for key in ('state','phase','cleanup') if key in result}
