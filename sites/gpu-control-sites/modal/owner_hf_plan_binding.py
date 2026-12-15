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
