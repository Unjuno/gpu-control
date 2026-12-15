"""Check a privately pulled exact kernel against its reviewed run binding.

The caller must authenticate the provider account and supply trusted, bounded
exact-version status and pull functions. This verifies submission identity,
not a mounted dataset version, GPU usage, success, isolation, provider cleanup,
or artifact integrity. A matching runner contains input hash checks but does not
independently attest that those checks were executed.
"""
import hashlib
import json
import re
from pathlib import Path

from owner_kaggle_metadata import make_owner_kaggle_metadata
from owner_kaggle_submit import _read_regular
from provider_runtime.kaggle_backend import KaggleBackend


def verify_private_kernel_contents(*, owner, run_id, version, accelerator, runner_sha256,
                                   observe_exact, pull_exact):
    expected = make_owner_kaggle_metadata(owner, run_id, accelerator)
    if (type(version) is not int or version != 1 or not isinstance(runner_sha256, str) or
            re.fullmatch(r'[a-f0-9]{64}', runner_sha256) is None):
        raise ValueError('invalid_kernel_binding')
    ref = f'{expected["id"]}/{version}'
    def check():
        value = observe_exact(ref)
        return (isinstance(value, dict) and value.get('kernel_id') == expected['id'] and
                value.get('private') is True and value.get('versionNumber') == version and
                type(value.get('versionNumber')) is int and value.get('status') in
                {'queued', 'pending', 'running', 'complete', 'error', 'cancelled'})
    if not check():
        raise ValueError('kernel_not_verified')
    root = Path(pull_exact(ref))
    if root.is_symlink() or not root.is_dir():
        raise ValueError('kernel_not_verified')
    runner = _read_regular(root / 'runner.py', 2 * 1024 * 1024)
    try:
        metadata = json.loads(_read_regular(root / 'kernel-metadata.json', 8192))
        # Kaggle resolves an empty default GPU image to its own immutable image
        # when a kernel is pulled. Accept only the exact official repository
        # and digest form; this does not attest a preselected image digest.
        if isinstance(metadata, dict) and isinstance(metadata.get('docker_image'), str) and re.fullmatch(
                r'gcr\.io/kaggle-private-byod/python@sha256:[a-f0-9]{64}', metadata['docker_image']):
            metadata = {**metadata, 'docker_image': ''}
        if (hashlib.sha256(runner).hexdigest() != runner_sha256 or
                KaggleBackend._metadata_projection(metadata) != KaggleBackend._metadata_projection(expected)):
            raise ValueError('kernel_not_verified')
    except (ValueError, UnicodeDecodeError, RuntimeError) as exc:
        raise ValueError('kernel_not_verified') from exc
    if not check():
        raise ValueError('kernel_not_verified')
    return {'state': 'submitted', 'kernel_id': expected['id'], 'version': version,
            'dataset_id': expected['dataset_sources'][0], 'runner_sha256': runner_sha256,
            'private': True, 'binding_verified': True}
