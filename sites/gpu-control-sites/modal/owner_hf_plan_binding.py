"""Bind an HF worker request to the exact owner-scoped Sites plan bytes.

The caller must still authenticate the transport, ensure the saved plan was
selected by run ID, and establish provider/workload isolation.
"""
import hashlib
import hmac
import json
import re


def _unique_object(pairs):
    value = {}
    for key,item in pairs:
        if key in value:
            raise ValueError('duplicate_plan_key')
        value[key]=item
    return value


def validate_owner_hf_plan_binding(owner, plan_fingerprint, saved_plan_json, plan):
    if (not isinstance(owner,str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}',owner) is None or
            not isinstance(plan_fingerprint,str) or re.fullmatch(r'[a-f0-9]{64}',plan_fingerprint) is None or
            not isinstance(saved_plan_json,str) or not isinstance(plan,dict) or
            not isinstance(plan.get('run_id'),str) or re.fullmatch(r'[a-f0-9]{32}',plan['run_id']) is None):
        raise ValueError('invalid_hf_result_identity')
    try:
        if len(saved_plan_json.encode('utf-8')) > 65536:
            raise ValueError()
        saved=json.loads(saved_plan_json,object_pairs_hook=_unique_object,
            parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid_plan_number')))
        if not isinstance(saved,dict) or 'run_id' in saved:
            raise ValueError()
        supplied={key:value for key,value in plan.items() if key != 'run_id'}
        canonical=lambda value:json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
        if canonical(saved) != canonical(supplied):
            raise ValueError()
        # JS: sha256(JSON.stringify([owner, saved_plan_json])).  The owner is
        # ASCII; invalid Unicode fails closed rather than changing the hash.
        encoded=json.dumps([owner,saved_plan_json],ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')
        actual=hashlib.sha256(encoded).hexdigest()
    except (ValueError,TypeError,UnicodeError,RecursionError) as exc:
        raise ValueError('invalid_hf_result_identity') from exc
    if not hmac.compare_digest(actual,plan_fingerprint):
        raise ValueError('invalid_hf_result_identity')


def _hf_receipt_key(owner, arguments):
    if (not isinstance(arguments, dict) or set(arguments) != {
            'run_id', 'approved_plan', 'saved_plan_json', 'plan_fingerprint', 'owner_hf_result_request'
    } or arguments['owner_hf_result_request'] != {}):
        raise ValueError('invalid_hf_receipt_request')
    plan = arguments['approved_plan']
    validate_owner_hf_plan_binding(owner, arguments['plan_fingerprint'], arguments['saved_plan_json'], plan)
    if (plan['run_id'] != arguments['run_id'] or plan.get('provider') != 'huggingface_space' or
            plan.get('execution_kind') != 'owner_selected_python' or
            not isinstance(plan.get('manifest'), dict) or plan['manifest'].get('task') != 'evaluate' or
            type(plan.get('provider_max_cost_microusd')) is not int or plan['provider_max_cost_microusd'] != 0 or
            plan.get('paid_fallback_allowed') is not False or
            not isinstance(plan.get('commit'), str) or not re.fullmatch('[a-f0-9]{40}', plan['commit'])):
        raise ValueError('invalid_hf_receipt_request')
    return f"hf-eval-v1:{plan['run_id']}:{arguments['plan_fingerprint']}"


def _bounded_receipt(owner, arguments, receipt):
    fields = {'owner', 'run_id', 'plan_fingerprint', 'source_commit', 'report_sha256', 'result'}
    if (not isinstance(receipt, dict) or set(receipt) not in (fields, fields | {'tensor_observation'})
            or receipt['owner'] != owner or receipt['run_id'] != arguments['run_id'] or
            receipt['plan_fingerprint'] != arguments['plan_fingerprint'] or
            receipt['source_commit'] != arguments['approved_plan']['commit'] or
            not isinstance(receipt['report_sha256'], str) or not re.fullmatch('[a-f0-9]{64}', receipt['report_sha256'])):
        raise ValueError('invalid_hf_receipt')
    result = receipt['result']
    fields = {'state', 'exit_code', 'gpu_used', 'cleanup', 'metrics', 'artifacts',
              'output', 'output_truncated', 'checkpoint'}
    if (not isinstance(result, dict) or set(result) not in (fields, fields | {'failure_code'}) or
            result['state'] not in ('completed_gpu_unverified', 'failed') or
            result['gpu_used'] is not None or result['cleanup'] != 'unknown'):
        raise ValueError('invalid_hf_receipt')
    if 'tensor_observation' in receipt:
        validate_tensor_observation(receipt['tensor_observation'], arguments['approved_plan'],
                                    arguments['plan_fingerprint'], receipt['report_sha256'])
    data = json.dumps(receipt, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()
    if len(data) > 65536:
        raise ValueError('invalid_hf_receipt')
    return data


def save_verified_hf_receipt(store, owner, arguments, receipt):
    """Trusted adapter only, after independent output verification. Never expose as an RPC."""
    key = _hf_receipt_key(owner, arguments)
    data = _bounded_receipt(owner, arguments, receipt)
    if store.put(key, data, skip_if_exists=True) is not True and store.get(key) != data:
        raise ValueError('hf_receipt_conflict')


def read_owner_hf_receipt(store, owner, arguments):
    key = _hf_receipt_key(owner, arguments)
    data = store.get(key)
    if data is None:
        return {'state': 'unknown', 'reason': 'HF_RESULT_NOT_OBSERVED'}
    if not isinstance(data, bytes) or len(data) > 65536:
        raise ValueError('invalid_hf_receipt')
    receipt = json.loads(data, object_pairs_hook=_unique_object)
    if _bounded_receipt(owner, arguments, receipt) != data:
        raise ValueError('invalid_hf_receipt')
    return receipt


def validate_tensor_observation(value, plan, fingerprint, report_hash):
    # This is correlation evidence from the trusted parent, never a signature
    # or a claim that all model operations used the GPU.
    if (not isinstance(value,dict) or set(value) != {
            'run_id','plan_fingerprint','report_sha256','space_revision','commands','synchronized_cuda_matmuls'} or
            value['run_id'] != plan['run_id'] or value['plan_fingerprint'] != fingerprint or
            value['report_sha256'] != report_hash or not isinstance(value['space_revision'],str) or
            not re.fullmatch('[a-f0-9]{40}',value['space_revision']) or
            value['space_revision'] != plan.get('expected_space_revision') or
            plan.get('accelerator') != 'ZeroGPU' or type(plan.get('gpu_count')) is not int or plan['gpu_count'] != 1 or
            type(value['commands']) is not int or type(value['synchronized_cuda_matmuls']) is not int or
            not 1 <= value['synchronized_cuda_matmuls'] < value['commands'] <= 2048):
        raise ValueError('invalid_hf_tensor_observation')


def claim_hf_execution_once(owner, run_id, fingerprint, revision, *, key, now):
    """Trusted adapter only, after owner and isolation checks. Never retry a lost reply."""
    import http.client
    if (not isinstance(owner,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}',owner)
            or not isinstance(key,bytes) or len(key)!=32 or type(now) is not int or now<1
            or not all(isinstance(v,str) and re.fullmatch(f'[a-f0-9]{{{size}}}',v)
                       for v,size in ((run_id,32),(fingerprint,64),(revision,40)))):
        return False
    message='\n'.join(('gpu-control/hf-eval-claim/v1',run_id,fingerprint,revision,str(now)))
    body=json.dumps(dict(run_id=run_id,fingerprint=fingerprint,revision=revision,issued_at=now,
                         signature=hmac.digest(key,message.encode('ascii'),'sha256').hex()))
    connection=http.client.HTTPSConnection('gpu-control-sites.unjuno.chatgpt.site',timeout=5)
    try:
        connection.request('POST','/internal/hf/evaluation-claim',body,{'Content-Type':'application/json'})
        response=connection.getresponse()
        return response.status==200 and response.read(65)==b'{"accepted":true}'
    except (OSError,http.client.HTTPException):
        return False
    finally:
        connection.close()
