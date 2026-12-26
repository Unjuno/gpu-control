"""Fixed RunPod source preparation bound to the owner's saved plan.

Runs in a trusted CPU sandbox. It never imports or executes repository code.
The caller reserves costs and enforces the one-shot stage claim.
"""
import json
import os
from functools import partial

from custom_training_dependencies import (RUNPOD_WHEEL_BYTES, download_locked_wheels, runpod_wheel_limit,
                                          standalone_plan, stage_without_wheels)
from custom_training_backend import CustomTrainingBackend
from custom_training_stage import stage_to_mounts
from owner_runpod_source_contract import validate_request



def stage(request, *, source_token=None, stage_fn=stage_to_mounts):
    plan = validate_request(request)
    # Resolve all metadata against the receiver limits before fetching even
    # the first wheel. Older plans retain their original 2 GiB bound.
    download = (stage_without_wheels if standalone_plan(plan, 'runpod_gpu') else
                partial(download_locked_wheels, max_total_bytes=runpod_wheel_limit(plan),
                        max_wheel_bytes=RUNPOD_WHEEL_BYTES))
    result = stage_fn(plan['repository'], plan['commit'], plan['run_id'], source_token=source_token,
                      experiment_overlay=plan.get('experiment_overlay'),
                      download=download)
    if not CustomTrainingBackend.valid_runpod_stage_binding(result, plan):
        raise ValueError('training_source_binding_mismatch')
    return {'state': 'source_ready', 'binding': result}


def main():
    raw = os.environ.pop('GPU_CONTROL_RUNPOD_SOURCE_REQUEST')
    token = os.environ.pop('GPU_CONTROL_SOURCE_TOKEN', None) or None
    if len(raw.encode('utf-8')) > 131072:
        raise ValueError('invalid_runpod_source_stage')
    request = json.loads(raw)
    try:
        result = stage(request, source_token=token)
    except ValueError as error:
        # Only a known local capacity failure may become a no-send receipt.
        # A cleanup fault is distinct and must remain uncertain. Never print
        # package names, private source or provider error text.
        if str(error) != 'training_wheelhouse_too_large':
            raise
        result = {'state':'blocked', 'reason':'RUNPOD_DEPENDENCY_SIZE_EXCEEDED'}
    print(json.dumps(result, sort_keys=True, separators=(',', ':')), flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        print('{"state":"error","reason":"RUNPOD_SOURCE_STAGE_FAILED"}', flush=True)
        raise SystemExit(1) from None
