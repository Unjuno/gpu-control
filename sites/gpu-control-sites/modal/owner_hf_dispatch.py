"""Owner evaluation dispatcher. No repository interpreter runs on the adapter."""
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time

from custom_training_fetch import valid_source_token
from owner_hf_capacity import CONTROL_RESERVE, bind_capacity
from owner_hf_review import current_review, digest
from owner_hf_plan_binding import validate_owner_hf_plan_binding, read_owner_hf_receipt
from owner_hf_sender import send_once
from owner_hf_source import assemble_owner_hf_inputs


def _bound(owner, request):
    if not isinstance(request, dict) or set(request) != {'run_id','plan_fingerprint','saved_plan_json'}:
        raise ValueError('invalid_hf_request')
    plan = json.loads(request['saved_plan_json'])
    plan['run_id'] = request['run_id']
    validate_owner_hf_plan_binding(owner, request['plan_fingerprint'], request['saved_plan_json'], plan)
    if (plan.get('provider') != 'huggingface_space' or plan.get('execution_kind') != 'owner_selected_python' or
            plan.get('manifest', {}).get('task') != 'evaluate' or plan.get('accelerator') != 'ZeroGPU' or
            type(plan.get('runtime_seconds')) is not int or not 1 <= plan['runtime_seconds'] <= 60 or
            type(plan.get('gpu_count')) is not int or plan['gpu_count'] != 1 or
            plan.get('paid_fallback_allowed') is not False or
            any(type(plan.get(field)) is not int or plan[field] != 0 for field in
                ('provider_max_cost_microusd', 'max_cost_microusd')) or
            plan.get('provider_resource_id') != 'gpu-control-provider-adapter/owner_hf_evaluation' or
            not re.fullmatch(r'[0-9a-f]{40}', plan.get('expected_space_revision','')) or
            not re.fullmatch(r'[0-9a-f]{40}', plan.get('control_plane_sha','')) or
            not re.fullmatch(r'hf-python-sha256:[a-f0-9]{64}', plan.get('image_digest',''))):
        raise ValueError('invalid_hf_target')
    return plan


_CREDIT_FIELDS = {'run_id','plan_fingerprint','adapter_commit','source','workspace',
                  'available_after_reservations_microusd','additional_charge_cap_microusd',
                  'observed_at','expires_at','covered_until','evidence_sha256','no_automatic_top_up'}


def _valid_funding(record, plan, fp, now):
    cost = record.get('staging_and_control_cap_microusd')
    if type(cost) is not int:
        return False
    if 'control_reservation_microusd' not in plan:
        return (cost == 0 and 'included_control' not in record and
                'adapter_commit' not in plan and 'additional_charge_cap_microusd' not in plan)
    credit = record.get('included_control')
    commit = os.environ.get('GPU_CONTROL_BUILD_COMMIT', '')
    return bool(
        re.fullmatch('[a-f0-9]{40}', commit) and plan.get('adapter_commit') == commit and
        plan.get('staging_and_control_cost') == 'included_modal_credit' and
        type(plan['control_reservation_microusd']) is int and
        plan['control_reservation_microusd'] == CONTROL_RESERVE == cost and
        type(plan.get('additional_charge_cap_microusd')) is int and plan['additional_charge_cap_microusd'] == 0 and
        isinstance(credit, dict) and set(credit) == _CREDIT_FIELDS and
        credit['run_id'] == plan['run_id'] and credit['plan_fingerprint'] == fp and
        credit['workspace'] == 'unjuno' and credit['source'] == 'modal_included_credit' and
        credit['adapter_commit'] == commit and credit['no_automatic_top_up'] is True and
        all(type(credit[k]) is int for k in ('available_after_reservations_microusd',
            'additional_charge_cap_microusd','covered_until','observed_at','expires_at')) and
        credit['additional_charge_cap_microusd'] == 0 and
        CONTROL_RESERVE <= credit['available_after_reservations_microusd'] <= 9007199254740991 and
        credit['observed_at'] <= now < now+120 < credit['expires_at'] <= credit['observed_at']+3600 and
        credit['covered_until'] >= credit['expires_at'] + 600 and
        isinstance(credit['evidence_sha256'], str) and re.fullmatch('[a-f0-9]{64}', credit['evidence_sha256']))


def _current_receiver(plan):
    """Contact only the reviewed host. Refuse drift even after a valid preflight."""
    from owner_hf_channel import observe_receipt_channel
    from huggingface_hub import HfApi
    try:
        api=HfApi(token=os.environ['HF_TOKEN'])
        info=api.space_info('Unjuno/gpu-control-owner-eval',timeout=4)
        if info.private is not True or info.id.lower()!='unjuno/gpu-control-owner-eval':
            return False
        metadata={'space_access':'verified','space_stage':str(info.runtime.stage),'space_revision':info.sha,
                  'zero_gpu_configured':info.runtime.hardware=='zero-a10g'}
        return observe_receipt_channel('unjuno',plan['expected_space_revision'],metadata,
            receiver_digest=plan['image_digest'])=='receiver_verified'
    except Exception:
        return False


def release(store, owner, request, *, allow_capacity=False, observe=None):
    """Read a short-lived, independently reviewed deployment record, never user flags."""
    plan = _bound(owner, request)
    if (os.environ.get('OWNER_HF_SEPARATE_SECRET_ENABLED') != 'true' or
            os.environ.get('OWNER_HF_RECOVERY_ENABLED') != 'true' or
            os.environ.get('OWNER_HF_EXPECTED_ACCOUNT','').lower() != 'unjuno' or
            os.environ.get('MAP_TRAINING_CONTROL_PLANE_SHA') != plan['control_plane_sha'] or
            not re.fullmatch('hf_[a-zA-Z0-9]{1,256}', os.environ.get('HF_TOKEN','')) or
            not re.fullmatch('[a-f0-9]{64}', os.environ.get('OWNER_HF_TRANSPORT_KEY','')) or
            plan.get('checkpoint_source') is not None):
        return None
    key = ('hf-release-v2:' + plan['run_id'] + ':' + request['plan_fingerprint']
           if 'control_reservation_microusd' in plan else 'hf-release-v1:' + plan['expected_space_revision'])
    record = store.get(key)
    now = int(time.time())
    if record is None and allow_capacity and 'control_reservation_microusd' in plan:
        record = bind_capacity(store, owner, plan, request['plan_fingerprint'],
                               os.environ.get('GPU_CONTROL_BUILD_COMMIT', ''), now, observe=observe)
        now = int(time.time())
    if isinstance(record,dict) and 'interactive_review_sha256' in record:
        active = current_review(store,owner,os.environ.get('GPU_CONTROL_BUILD_COMMIT',''),now)
        if not active or record['interactive_review_sha256'] != digest(active):
            return None
    if (not isinstance(record, dict) or record.get('owner') != owner or
            type(record.get('verified_at')) is not int or type(record.get('expires_at')) is not int or
            not record['verified_at'] <= now < record['expires_at'] <= record['verified_at'] + 3600 or
            record.get('space_revision') != plan['expected_space_revision'] or
            record.get('control_plane_sha') != plan['control_plane_sha'] or
            record.get('image_digest') != plan['image_digest'] or
            not all(record.get(k) is True for k in ('private_space','security_reviewed','scratch_bounded',
                'isolation_verified','prepaid_extension_disabled','recovery_verified','cleanup_supported',
                'source_transport_verified')) or
            type(record.get('provider_cost_cap_microusd')) is not int or record['provider_cost_cap_microusd'] != 0 or
            not _valid_funding(record, plan, request['plan_fingerprint'], now) or
            ('control_reservation_microusd' in plan and not _current_receiver(plan))):
        return None
    fields = ('space_revision','control_plane_sha','image_digest','isolation_verified',
              'prepaid_extension_disabled','recovery_verified','cleanup_supported','source_transport_verified',
              'provider_cost_cap_microusd','staging_and_control_cap_microusd')
    return {**{k:record[k] for k in fields}, 'run_id':plan['run_id'],
            **({'included_control': record['included_control']} if 'included_control' in record else {}),
            'plan_fingerprint':request['plan_fingerprint'], 'observed_at':now}


def _stage(root, plan, token):
    # Only the fixed stager receives the short-lived GitHub installation token.
    # No caller-controlled sys.path, credentials in argv or inherited provider env.
    script = Path(__file__).resolve().with_name('owner_hf_stage.py')
    env = {'PATH':'/usr/local/bin:/usr/bin:/bin', 'HOME':str(root), 'TMPDIR':str(root),
           'PYTHONNOUSERSITE':'1','PYTHONDONTWRITEBYTECODE':'1'}
    payload = json.dumps({'plan':plan,'source_token':token},separators=(',',':')).encode()
    with subprocess.Popen([sys.executable, str(script)], cwd=root, env=env, start_new_session=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        try:
            out,_ = proc.communicate(payload, timeout=70)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            raise ValueError('hf_source_timeout') from None
        if proc.returncode or len(out)>8192:
            raise ValueError('hf_source_failed')
    return json.loads(out)


def _close_before_send(store, run, fp, reason):
    """Compete for the sender's exact one-shot slot. Never overwrite a send."""
    slot = 'hf-send-v1:' + run
    stop = {'fingerprint': fp, 'rejection': reason}
    if store.get('hf-stage-v1:' + run) != fp:
        return None
    if store.put(slot, stop, skip_if_exists=True) is not True and store.get(slot) != stop:
        return None
    return {'state': 'not_sent', 'run_id': run, 'plan_fingerprint': fp, 'reason': reason}


def recover_unsent(store, owner, arguments, receipt):
    """Called only after authenticated, plan-bound receipt recovery returned empty."""
    if receipt != {'state': 'unknown', 'reason': 'HF_RESULT_NOT_OBSERVED'}:
        return receipt
    run, fp, plan = arguments['run_id'], arguments['plan_fingerprint'], arguments['approved_plan']
    validate_owner_hf_plan_binding(owner, fp, arguments['saved_plan_json'], plan)
    if plan['run_id'] != run or plan.get('control_reservation_microusd') != CONTROL_RESERVE:
        return receipt
    slot = store.get('hf-send-v1:' + run)
    if store.get('hf-stage-v1:' + run) != fp:
        return receipt
    for reason in ('HF_SOURCE_PREPARATION_FAILED', 'HF_EXPIRED_BEFORE_SEND'):
        if slot == {'fingerprint': fp, 'rejection': reason}:
            return {'state': 'not_sent', 'run_id': run, 'plan_fingerprint': fp, 'reason': reason}
    if slot is not None:
        return receipt
    # Older adapters could finish without recording a preparation failure.
    # Require the original per-run grant, wait beyond the entire adapter
    # lifetime and seal the send slot atomically. A missing receipt alone
    # proves nothing. Sites independently checks expiry and the GPU claim.
    grant = store.get('hf-release-v2:' + run + ':' + fp)
    if not isinstance(grant, dict) or not isinstance(grant.get('included_control'), dict):
        return receipt
    credit = grant['included_control']
    end = grant.get('expires_at')
    if (grant.get('owner') != owner or grant.get('space_revision') != plan.get('expected_space_revision') or
            grant.get('control_plane_sha') != plan.get('control_plane_sha') or
            grant.get('image_digest') != plan.get('image_digest') or
            credit.get('adapter_commit') != plan.get('adapter_commit') or
            credit.get('run_id') != run or credit.get('plan_fingerprint') != fp or
            type(end) is not int or credit.get('expires_at') != end or
            not 300 <= int(time.time()) - end <= 86400):
        return receipt
    return _close_before_send(store, run, fp, 'HF_EXPIRED_BEFORE_SEND') or receipt


def dispatch(store, owner, arguments):
    request = dict(arguments)
    token = request.pop('source_token',None)
    supplied = request.pop('approved_plan',None)
    if request.pop('owner_hf_evaluation_request',None) != {} or (token is not None and not valid_source_token(token)):
        raise ValueError('invalid_hf_dispatch')
    plan = _bound(owner,request)
    validate_owner_hf_plan_binding(owner,request['plan_fingerprint'],request['saved_plan_json'],supplied)
    if supplied['run_id'] != plan['run_id']:
        raise ValueError('invalid_hf_dispatch')
    receipt_request = dict(request, approved_plan=plan, owner_hf_result_request={})
    result = read_owner_hf_receipt(store,owner,receipt_request)
    proofs = []
    if 'result' not in result:
        if not release(store,owner,request):
            return {'state':'blocked','reason':'HF_RELEASE_UNVERIFIED'}
        if store.put('hf-stage-v1:'+plan['run_id'],request['plan_fingerprint'],skip_if_exists=True) is not True:
            return {'state':'uncertain'}
        deadline = time.monotonic()+105
        root = None
        preparing = True
        try:
            with tempfile.TemporaryDirectory(prefix='hf-owner-') as folder:
                root = Path(folder)
                binding = _stage(root,plan,token)
                objects = root/'sources'/plan['run_id']
                stream,descriptor = assemble_owner_hf_inputs(objects=objects,wheelhouse=objects/'wheelhouse',
                    plan=plan,stage_binding=binding,temporary_parent=root,deadline=deadline)
                with stream:
                    preparing = False
                    if not release(store,owner,request):
                        return {'state':'blocked','reason':'HF_RELEASE_EXPIRED'}
                    result = send_once(store,owner,receipt_request,descriptor,stream,
                        transport_key=bytes.fromhex(os.environ['OWNER_HF_TRANSPORT_KEY']),
                        hf_token=os.environ['HF_TOKEN'],deadline=deadline,release_proofs=proofs)
        except (OSError, ValueError, TimeoutError):
            if (preparing and root is not None and _stage_removed(root) and
                    plan.get('control_reservation_microusd') == CONTROL_RESERVE):
                return _close_before_send(store, plan['run_id'], request['plan_fingerprint'],
                                          'HF_SOURCE_PREPARATION_FAILED') or {'state': 'uncertain'}
            raise
        if len(proofs)==1 and 'result' in result and _stage_removed(root):
            # The unsigned model report cannot create this marker. The Space
            # signs the owner, plan, report, revision and CUDA counts. Preserve
            # the ordinary receipt even when the cleanup journal is unavailable.
            try:
                store.put('hf-cleanup-v1:'+plan['run_id'], proofs[0], skip_if_exists=True)
            except Exception:
                pass
    return {'state':'received' if 'result' in result else 'uncertain','run_id':plan['run_id'],
            'plan_fingerprint':request['plan_fingerprint'],
            **cleanup_evidence(store, result)}


def _stage_removed(root):
    try:
        root.lstat()
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return False


def cleanup_evidence(store, receipt):
    if not receipt.get('tensor_observation') or receipt.get('result',{}).get('state')!='completed_gpu_unverified':
        return {}
    try:
        proof=store.get('hf-cleanup-v1:'+receipt['run_id'])
    except Exception:
        return {}
    return {'release_proof':proof} if isinstance(proof,str) and re.fullmatch('[0-9a-f]{64}',proof) else {}
