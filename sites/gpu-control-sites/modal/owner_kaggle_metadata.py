"""Build private offline Kaggle metadata for a single owner-bound run.

This does not upload data or run a kernel. The caller must separately verify
dataset ownership, visibility and the expected content digest at execution.
"""
import re

# Shared upload eligibility and read-only recovery transfer ceiling.
OWNER_KAGGLE_RECOVERY_MAX_BYTES = 64 * 1024 * 1024
# Kaggle expands uploaded .zip files when creating a Dataset. Keep the exact
# archive bytes under a non-archive extension for new provider uploads.
OWNER_KAGGLE_SOURCE_BUNDLE = 'source.gcbundle'
OWNER_KAGGLE_LEGACY_SOURCE_BUNDLE = 'source.zip'


def _validate_identity(owner, run_id):
    if (not isinstance(owner, str) or
            re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,49}', owner) is None or
            not isinstance(run_id, str) or re.fullmatch(r'[a-f0-9]{32}', run_id) is None):
        raise ValueError('invalid_owner_kaggle_identity')


def make_owner_dataset_metadata(owner, run_id):
    _validate_identity(owner, run_id)
    slug = 'gc-source-' + run_id
    # A mixed snapshot can have multiple licenses. Do not declare it public
    # domain or grant a new license by guessing from a repository.
    return {'id': f'{owner}/{slug}', 'title': slug, 'licenses': [{'name': 'unknown'}]}


def make_owner_kaggle_metadata(owner, run_id, accelerator):
    _validate_identity(owner, run_id)
    if not isinstance(accelerator, str) or accelerator not in {'NvidiaTeslaT4', 'NvidiaL4', 'NvidiaL4X1'}:
        raise ValueError('invalid_owner_kaggle_identity')
    slug = 'gc-run-' + run_id
    return {'id': f'{owner}/{slug}', 'title': slug, 'code_file': 'runner.py',
            'language': 'python', 'kernel_type': 'script', 'is_private': True,
            'enable_gpu': True, 'enable_tpu': False, 'enable_internet': False,
            'docker_image': '', 'machine_shape': accelerator,
            'dataset_sources': [make_owner_dataset_metadata(owner, run_id)['id']],
            'competition_sources': [], 'kernel_sources': [], 'model_sources': []}
