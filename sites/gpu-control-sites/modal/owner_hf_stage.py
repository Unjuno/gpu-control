"""Fixed trusted source preparation entrypoint. Never execute repository code."""
import json
import os
from pathlib import Path
import sys

from custom_training_stage import stage_to_mounts
from custom_training_backend import CustomTrainingBackend
from owner_hf_input import no_additional_wheels
from custom_training_dependencies import download_locked_wheels


def prepare(root, plan, token, *, stage=stage_to_mounts):
    sources, checkpoints = root/'sources', root/'checkpoints'
    sources.mkdir(mode=0o700)
    checkpoints.mkdir(mode=0o700)
    empty = no_additional_wheels(plan)
    def no_download(lock, destination, **kwargs):
        if lock.read_bytes() not in (b'# no additional wheels', b'# no additional wheels\n'):
            raise ValueError('training_lock_mismatch')
        return download_locked_wheels(lock, destination, allow_empty=True, **kwargs)
    binding = stage(plan['repository'], plan['commit'], plan['run_id'],
                    source_root=sources, checkpoint_root=checkpoints,
                    source_token=token, experiment_overlay=plan.get('experiment_overlay'),
                    max_dataset_bytes=56 * 1024**2, **({'download': no_download} if empty else {}))
    if not CustomTrainingBackend._valid_stage_binding(binding, plan, allow_empty=empty):
        raise ValueError('training_source_binding_mismatch')
    return binding


if __name__ == '__main__':
    import resource
    # _stage enforces 70 seconds of wall time on this whole process group.
    # Leave ITIMER_REAL exclusively to the locked-wheel downloader, which
    # rejects even an empty lock while another SIGALRM is armed.
    resource.setrlimit(resource.RLIMIT_CPU, (75, 75))
    resource.setrlimit(resource.RLIMIT_FSIZE, (128 * 1024**2,)*2)
    raw = sys.stdin.buffer.read(131073)
    if len(raw) > 131072:
        raise ValueError('invalid_hf_source')
    request = json.loads(raw)
    binding = prepare(Path.cwd(), request['plan'], request.get('source_token'))
    sys.stdout.write(json.dumps(binding, separators=(',', ':')))
