import json

import pytest

from owner_kaggle_kernel_stage import stage_owner_kernel
from owner_kaggle_kernel_verify import verify_private_kernel_contents


def fixture(tmp_path):
    root = tmp_path / 'kernel'
    staged = stage_owner_kernel(root, owner='example', run_id='a' * 32, accelerator='NvidiaTeslaT4',
        source_sha256='1' * 64, manifest_sha256='2' * 64, lock_sha256='3' * 64,
        wheelhouse_sha256='4' * 64, entrypoint='train.py', runtime_seconds=60)
    calls = []
    def observe(ref):
        calls.append(ref)
        return {'kernel_id': staged['kernel_id'], 'private': True, 'versionNumber': 1, 'status': 'running'}
    args = dict(owner='example', run_id='a' * 32, version=1, accelerator='NvidiaTeslaT4',
                runner_sha256=staged['runner_sha256'], observe_exact=observe, pull_exact=lambda _: root)
    return root, args, calls


def test_private_exact_kernel_is_attested_only_after_two_status_checks(tmp_path):
    _root, args, calls = fixture(tmp_path)
    result = verify_private_kernel_contents(**args)
    assert result['binding_verified'] is True and result['private'] is True
    # Version 1 is the kernel version, not an attested Dataset version.
    assert result['version'] == 1 and 'dataset_version' not in result
    assert calls == ['example/gc-run-' + 'a' * 32 + '/1'] * 2


def test_kaggle_resolved_immutable_gpu_image_is_accepted(tmp_path):
    root, args, _calls = fixture(tmp_path)
    path = root / 'kernel-metadata.json'
    metadata = json.loads(path.read_text())
    metadata['docker_image'] = 'gcr.io/kaggle-private-byod/python@sha256:' + 'a' * 64
    path.write_text(json.dumps(metadata))
    assert verify_private_kernel_contents(**args)['binding_verified'] is True


@pytest.mark.parametrize('image', ['gcr.io/kaggle-private-byod/python:latest',
    'gcr.io/kaggle-private-byod/python@sha256:' + 'A' * 64,
    'gcr.io/kaggle-private-byod/python-other@sha256:' + 'a' * 64,
    'example.com/python@sha256:' + 'a' * 64])
def test_nonofficial_or_mutable_gpu_images_are_rejected(tmp_path, image):
    root, args, _calls = fixture(tmp_path)
    path = root / 'kernel-metadata.json'
    metadata = json.loads(path.read_text())
    metadata['docker_image'] = image
    path.write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match='kernel_not_verified'):
        verify_private_kernel_contents(**args)


@pytest.mark.parametrize('mutation', ['script', 'public', 'internet', 'different_dataset'])
def test_changed_kernel_or_metadata_is_rejected(tmp_path, mutation):
    root, args, _calls = fixture(tmp_path)
    if mutation == 'script':
        (root / 'runner.py').write_text('changed')
    else:
        path = root / 'kernel-metadata.json'
        metadata = json.loads(path.read_text())
        if mutation == 'public': metadata['is_private'] = False
        if mutation == 'internet': metadata['enable_internet'] = True
        if mutation == 'different_dataset': metadata['dataset_sources'] = ['example/other']
        path.write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match='kernel_not_verified'):
        verify_private_kernel_contents(**args)


def test_public_kernel_cannot_be_attested_even_with_private_pulled_metadata(tmp_path):
    _root, args, _calls = fixture(tmp_path)
    args['observe_exact'] = lambda _: {'kernel_id': 'example/gc-run-' + 'a' * 32,
                                       'private': False, 'versionNumber': 1, 'status': 'running'}
    with pytest.raises(ValueError, match='kernel_not_verified'):
        verify_private_kernel_contents(**args)
