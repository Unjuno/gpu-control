"""Fixed trusted source preparation entrypoint. Never execute repository code."""
import json
import os
from pathlib import Path
import sys

from custom_training_stage import stage_to_mounts
from custom_training_backend import CustomTrainingBackend


def prepare(root, plan, token, *, stage=stage_to_mounts):
    sources, checkpoints = root/'sources', root/'checkpoints'
    sources.mkdir(mode=0o700)
    checkpoints.mkdir(mode=0o700)
    binding = stage(plan['repository'], plan['commit'], plan['run_id'],
                    source_root=sources, checkpoint_root=checkpoints,
                    source_token=token, experiment_overlay=plan.get('experiment_overlay'),
                    max_dataset_bytes=56 * 1024**2)
    if not CustomTrainingBackend._valid_stage_binding(binding, plan):
        raise ValueError('training_source_binding_mismatch')
    return binding


if __name__ == '__main__':
    import resource
    import signal
    signal.alarm(75)
    resource.setrlimit(resource.RLIMIT_FSIZE, (128 * 1024**2,)*2)
    raw = sys.stdin.buffer.read(131073)
    if len(raw) > 131072:
        raise ValueError('invalid_hf_source')
    request = json.loads(raw)
    binding = prepare(Path.cwd(), request['plan'], request.get('source_token'))
    sys.stdout.write(json.dumps(binding, separators=(',', ':')))
