"""Validate the authenticated RunPod source-stage request without launching it."""
import hashlib
import json
import re

from custom_training_plan import validate_custom_command
from owner_hf_plan_binding import validate_owner_hf_plan_binding


def validate_request(request):
    if not isinstance(request, dict) or set(request) != {'owner', 'plan_fingerprint', 'saved_plan_json', 'plan'}:
        raise ValueError('invalid_runpod_source_stage')
    plan = request['plan']
    validate_owner_hf_plan_binding(request['owner'], request['plan_fingerprint'], request['saved_plan_json'], plan)
    if (plan.get('provider') != 'runpod_gpu' or plan.get('execution_kind') != 'owner_selected_python' or
            not isinstance(plan.get('manifest'), dict) or plan['manifest'].get('python_version') != '3.12' or
            not isinstance(plan.get('repository'), str) or
            re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}', plan['repository']) is None or
            plan['repository'].split('/')[1] in ('.', '..') or
            not isinstance(plan.get('commit'), str) or re.fullmatch(r'[a-f0-9]{40}', plan['commit']) is None):
        raise ValueError('invalid_runpod_source_stage')
    entrypoint = validate_custom_command(plan.get('command'), allow_arguments=True)
    if (plan['manifest'].get('entrypoint') != entrypoint or
            plan['manifest'].get('dependencies_lock') != plan.get('dependencies_lock') or
            plan['manifest'].get('arguments', []) != plan['command'][2:]):
        raise ValueError('invalid_runpod_source_stage')
    overlay = plan.get('experiment_overlay')
    if overlay is not None:
        if (not isinstance(overlay, dict) or set(overlay) != {'manifest_json', 'lock_text'} or
                not isinstance(overlay['manifest_json'], str) or not isinstance(overlay['lock_text'], str) or
                not 1 <= len(overlay['manifest_json'].encode('utf-8')) <= 8192 or
                not 1 <= len(overlay['lock_text'].encode('utf-8')) <= 32768 or
                hashlib.sha256(overlay['manifest_json'].encode('utf-8')).hexdigest() != plan.get('manifest_sha256') or
                hashlib.sha256(overlay['lock_text'].encode('utf-8')).hexdigest() != plan.get('lock_sha256') or
                plan.get('dependencies_lock') != '.gpu-control/generated-requirements.lock'):
            raise ValueError('invalid_runpod_source_stage')
        try:
            if json.loads(overlay['manifest_json']) != plan['manifest']:
                raise ValueError('invalid_runpod_source_stage')
        except (ValueError, TypeError):
            raise ValueError('invalid_runpod_source_stage') from None
    return plan


