from types import SimpleNamespace
import shutil

import pytest

from owner_kaggle_kernel_stage import stage_owner_kernel
from owner_kaggle_submit import submit_owner_kernel
from test_owner_kaggle_upload import Store


def args(tmp_path, runner):
    owner, run_id = 'example', 'a' * 32
    stage = tmp_path / 'kernel'
    assembled = stage_owner_kernel(stage, owner=owner, run_id=run_id, accelerator='NvidiaTeslaT4',
        source_sha256='1' * 64, manifest_sha256='2' * 64, lock_sha256='3' * 64,
        wheelhouse_sha256='4' * 64, entrypoint='train.py', runtime_seconds=60)
    return dict(owner=owner, run_id=run_id, fingerprint='b' * 64, accelerator='NvidiaTeslaT4',
        runtime_seconds=60, runner_sha256=assembled['runner_sha256'], dataset_version=1,
        stage=stage, store=Store(), runner=runner, verify_absent=lambda _: True,
        verify_dataset=lambda owner, rid: {'dataset_id': owner + '/gc-source-' + rid,
                                           'private': True, 'status': 'ready', 'version': 1})


def test_exact_kernel_is_submitted_at_most_once(tmp_path):
    calls = []
    def runner(argv):
        calls.append(argv)
        return SimpleNamespace(returncode=0, stdout='Kernel version 1 successfully pushed')
    inputs = args(tmp_path, runner)
    first = submit_owner_kernel(**inputs)
    assert first['state'] == 'submitted' and first['version'] == 1
    shutil.rmtree(inputs['stage'])
    assert submit_owner_kernel(**inputs) == first
    assert len(calls) == 1 and '--timeout' in calls[0]


@pytest.mark.parametrize('outcome', ['timeout', 'error', 'version2'])
def test_unknown_submit_outcome_never_retries(tmp_path, outcome):
    calls = []
    def runner(argv):
        calls.append(argv)
        if outcome == 'timeout':
            raise TimeoutError()
        return SimpleNamespace(returncode=1 if outcome == 'error' else 0,
                               stdout='Kernel version 2 successfully pushed')
    inputs = args(tmp_path, runner)
    assert submit_owner_kernel(**inputs)['state'] == 'uncertain'
    assert submit_owner_kernel(**inputs)['state'] == 'uncertain'
    assert len(calls) == 1


@pytest.mark.parametrize('preflight', ['public', 'different_version', 'existing_kernel'])
def test_submit_refuses_wrong_dataset_or_existing_kernel(tmp_path, preflight):
    calls = []
    inputs = args(tmp_path, lambda argv: calls.append(argv))
    if preflight == 'existing_kernel':
        inputs['verify_absent'] = lambda _: False
    else:
        inputs['verify_dataset'] = lambda owner, rid: {'dataset_id': owner + '/gc-source-' + rid,
            'private': preflight != 'public', 'status': 'ready', 'version': 2 if preflight == 'different_version' else 1}
    assert submit_owner_kernel(**inputs)['state'] == 'blocked'
    assert submit_owner_kernel(**inputs)['state'] == 'blocked'
    assert calls == []


def test_changed_script_cannot_be_submitted(tmp_path):
    calls = []
    inputs = args(tmp_path, lambda argv: calls.append(argv))
    (inputs['stage'] / 'runner.py').write_text('changed')
    with pytest.raises(ValueError, match='invalid_kernel_stage'):
        submit_owner_kernel(**inputs)
    assert calls == []
