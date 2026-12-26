"""Fixed RunPod source preparation bound to the owner's saved plan.

Runs in a trusted CPU sandbox. It never imports or executes repository code.
The caller reserves costs and enforces the one-shot stage claim.
"""
import json
import os

from custom_training_dependencies import standalone_plan, stage_without_wheels
from custom_training_backend import CustomTrainingBackend
from custom_training_stage import stage_to_mounts
from owner_runpod_source_contract import validate_request



def stage(request, *, source_token=None, stage_fn=stage_to_mounts):
    plan = validate_request(request)
    result = stage_fn(plan['repository'], plan['commit'], plan['run_id'], source_token=source_token,
                      experiment_overlay=plan.get('experiment_overlay'),
                      **({'download': stage_without_wheels} if standalone_plan(plan, 'runpod_gpu') else {}))
    if not CustomTrainingBackend.valid_runpod_stage_binding(result, plan):
        raise ValueError('training_source_binding_mismatch')
    return {'state': 'source_ready', 'binding': result}


def main():
    raw = os.environ.pop('GPU_CONTROL_RUNPOD_SOURCE_REQUEST')
    token = os.environ.pop('GPU_CONTROL_SOURCE_TOKEN', None) or None
    if len(raw.encode('utf-8')) > 131072:
        raise ValueError('invalid_runpod_source_stage')
    request = json.loads(raw)
    result = stage(request, source_token=token)
    print(json.dumps(result, sort_keys=True, separators=(',', ':')), flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        print('{"state":"error","reason":"RUNPOD_SOURCE_STAGE_FAILED"}', flush=True)
        raise SystemExit(1) from None
