"""Fixed CPU-only input preparation; never executes owner repository code.

The parent must authenticate and bind the request to its durable run claim.
The mounted source is restricted to that run by the Sandbox launcher.
"""
import base64
import json
import os
import time

from owner_runpod_stage_bridge import describe_owner_runpod_bundle, stage_owner_runpod_bundle


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('invalid_request')
        result[key] = value
    return result


def execute(request, *, key_b64=None, source_root='/source-store', deadline=None):
    common = {'mode', 'owner', 'plan_fingerprint', 'saved_plan_json', 'plan', 'stage_binding'}
    if not isinstance(request, dict) or request.get('mode') not in ('describe', 'upload'):
        raise ValueError('invalid_request')
    expected = common | ({'worker_plan', 'worker_fingerprint'} if request['mode'] == 'upload' else set())
    if set(request) != expected:
        raise ValueError('invalid_request')
    args = {name: request[name] for name in ('owner', 'plan_fingerprint', 'saved_plan_json', 'plan', 'stage_binding')}
    args.update(objects=source_root, wheelhouse=os.path.join(source_root, 'wheelhouse'), deadline=deadline)
    if request['mode'] == 'describe':
        if key_b64 is not None:
            raise ValueError('invalid_request')
        return {'state': 'described', 'metadata': describe_owner_runpod_bundle(**args)}
    if not isinstance(key_b64, str):
        raise ValueError('invalid_request')
    try:
        key = base64.b64decode(key_b64, validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError('invalid_request') from exc
    return stage_owner_runpod_bundle(**args, worker_plan=request['worker_plan'],
        worker_fingerprint=request['worker_fingerprint'], key=key)


def main():
    raw = os.environ.pop('GPU_CONTROL_RUNPOD_STAGE_REQUEST')
    key = os.environ.pop('GPU_CONTROL_RUNPOD_STAGE_KEY_B64', None)
    if len(raw.encode('utf-8')) > 196608:
        raise ValueError('invalid_request')
    request = json.loads(raw, object_pairs_hook=_unique,
        parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid_request')))
    result = execute(request, key_b64=key, deadline=time.monotonic() + 570)
    print(json.dumps(result, sort_keys=True, separators=(',', ':')), flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        print('{"state":"error","reason":"RUNPOD_INPUT_STAGE_FAILED"}', flush=True)
        raise SystemExit(1) from None
