import hashlib
import json

import pytest

from owner_kaggle_assembly import assemble_owner_kaggle_inputs
from test_owner_source_bundle import repository_with_commit


def fixture(tmp_path):
    repo, commit, _git = repository_with_commit(tmp_path)
    wheels = tmp_path / 'wheels'
    wheels.mkdir()
    wheel = wheels / 'example-1.0-py3-none-any.whl'
    wheel.write_bytes(b'wheel fixture')
    wheel_hash = hashlib.sha256(wheel.read_bytes()).hexdigest()
    wheelhouse_hash = hashlib.sha256(wheel_hash.encode()).hexdigest()
    plan = {'run_id': 'a' * 32, 'commit': commit, 'manifest_sha256': 'b' * 64,
            'lock_sha256': 'c' * 64, 'dependencies_lock': 'requirements.lock',
            'command': ['python', 'train.py'], 'runtime_seconds': 60}
    binding = {'commit': commit, 'manifest_sha256': plan['manifest_sha256'],
               'lock_sha256': plan['lock_sha256'], 'dependencies_lock': plan['dependencies_lock'],
               'entrypoint': 'train.py', 'wheelhouse_sha256': wheelhouse_hash,
               'wheelhouse_packages': 1, 'wheelhouse_bytes': wheel.stat().st_size}
    return repo, wheels, plan, binding


def test_assembles_bound_source_dataset_and_kernel(tmp_path):
    repo, wheels, plan, binding = fixture(tmp_path)
    target = tmp_path / 'assembled'
    result = assemble_owner_kaggle_inputs(target, objects=repo, wheelhouse=wheels,
        plan=plan, stage_binding=binding, kaggle_owner='example', accelerator='NvidiaTeslaT4')
    dataset = json.loads((target / 'dataset' / 'dataset-metadata.json').read_text())
    kernel = json.loads((target / 'kernel' / 'kernel-metadata.json').read_text())
    assert result['commit'] == plan['commit']
    assert result['dataset_id'] == dataset['id'] == kernel['dataset_sources'][0]
    assert result['source_sha256'] == hashlib.sha256((target / 'dataset' / 'source.zip').read_bytes()).hexdigest()
    assert kernel['is_private'] is True and kernel['enable_internet'] is False


@pytest.mark.parametrize('change', [{'commit': '0' * 40}, {'wheelhouse_bytes': 999}, {'wheelhouse_packages': 2},
                                     {'wheelhouse_sha256': '0' * 64}])
def test_binding_mismatch_does_not_leave_partial_inputs(tmp_path, change):
    repo, wheels, plan, binding = fixture(tmp_path)
    target = tmp_path / 'assembled'
    with pytest.raises(ValueError):
        assemble_owner_kaggle_inputs(target, objects=repo, wheelhouse=wheels,
            plan=plan, stage_binding={**binding, **change}, kaggle_owner='example', accelerator='NvidiaTeslaT4')
    assert not target.exists()
