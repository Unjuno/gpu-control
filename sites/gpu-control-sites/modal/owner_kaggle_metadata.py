"""Build private offline Kaggle metadata for a single owner-bound run.

This does not upload data or run a kernel. The caller must separately verify
dataset ownership, visibility and the expected content digest at execution.
"""
import re


def make_owner_kaggle_metadata(owner, run_id, accelerator):
    if (not isinstance(owner, str) or
            re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,49}', owner) is None or
            not isinstance(run_id, str) or re.fullmatch(r'[a-f0-9]{32}', run_id) is None or
            accelerator not in {'NvidiaTeslaT4', 'NvidiaL4', 'NvidiaL4X1'}):
        raise ValueError('invalid_owner_kaggle_identity')
    slug = 'gc-run-' + run_id
    return {'id': f'{owner}/{slug}', 'title': slug, 'code_file': 'runner.py',
            'language': 'python', 'kernel_type': 'script', 'is_private': True,
            'enable_gpu': True, 'enable_tpu': False, 'enable_internet': False,
            'docker_image': '', 'machine_shape': accelerator,
            'dataset_sources': [f'{owner}/gc-source-{run_id}'],
            'competition_sources': [], 'kernel_sources': [], 'model_sources': []}
