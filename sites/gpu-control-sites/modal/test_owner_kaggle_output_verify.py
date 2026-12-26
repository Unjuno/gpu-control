import hashlib
import json

import pytest

from owner_kaggle_output_verify import verify_owner_kaggle_output
from owner_kaggle_input import collect_owner_outputs


def fixture(root):
    output = root / 'checkpoint'
    output.mkdir()
    (output / 'checkpoint.pt').write_bytes(b'checkpoint')
    (output / 'metrics.json').write_text('{"loss": 0.5}')
    (output / 'artifacts').mkdir()
    (output / 'artifacts' / 'summary.txt').write_bytes(b'summary')
    result = collect_owner_outputs({'state': 'succeeded', 'exit_code': 0, 'output': 'ok',
        'output_truncated': False, 'gpu_activity_seen': False}, output, ['artifacts/summary.txt'])
    result['gpu_usage_evidence'] = 'unverified'
    (root / 'gpu-control-result.json').write_text(json.dumps(result))
    return result


def test_verified_files_are_reported_without_inventing_gpu_proof(tmp_path):
    fixture(tmp_path)
    result = verify_owner_kaggle_output(tmp_path, artifact_paths=['artifacts/summary.txt'])
    assert result['state'] == 'completed_gpu_unverified'
    assert result['gpu_used'] is None
    assert result['checkpoint']['sha256'] == hashlib.sha256(b'checkpoint').hexdigest()
    assert result['metrics']['values'] == {'loss': 0.5}
    assert result['artifacts'][0]['path'] == 'artifacts/summary.txt'


@pytest.mark.parametrize('mutation', ['checkpoint', 'metrics', 'artifact', 'result', 'symlink'])
def test_modified_or_unsafe_output_is_rejected(tmp_path, mutation):
    fixture(tmp_path)
    if mutation == 'checkpoint': (tmp_path / 'checkpoint' / 'checkpoint.pt').write_bytes(b'changed')
    if mutation == 'metrics': (tmp_path / 'checkpoint' / 'metrics.json').write_text('{"loss": 0.9}')
    if mutation == 'artifact': (tmp_path / 'checkpoint' / 'artifacts' / 'summary.txt').write_bytes(b'changed')
    if mutation == 'result': (tmp_path / 'gpu-control-result.json').write_text('{"state":"succeeded","state":"failed"}')
    if mutation == 'symlink':
        target = tmp_path / 'checkpoint' / 'artifacts' / 'summary.txt'
        target.unlink()
        target.symlink_to(tmp_path / 'checkpoint' / 'checkpoint.pt')
    with pytest.raises((ValueError, OSError)):
        verify_owner_kaggle_output(tmp_path, artifact_paths=['artifacts/summary.txt'])


def test_failed_run_retains_only_independently_verified_partial_checkpoint(tmp_path):
    fixture(tmp_path)
    path = tmp_path / 'gpu-control-result.json'
    result = json.loads(path.read_text())
    result.update(state='failed', failure_code='TRAINING_RUNTIME_LIMIT', exit_code=None,
                  metrics=None, artifacts=[])
    path.write_text(json.dumps(result))
    observed = verify_owner_kaggle_output(tmp_path, artifact_paths=['artifacts/summary.txt'])
    assert observed['state'] == 'failed' and observed['failure_code'] == 'TRAINING_RUNTIME_LIMIT'
    assert observed['checkpoint']['sha256'] == hashlib.sha256(b'checkpoint').hexdigest()
    assert observed['artifacts'] == []


@pytest.mark.parametrize('change', [
    {'gpu_usage_evidence': 'verified'}, {'gpu_activity_seen': True},
    {'exit_code': 1}, {'output': 'x' * 8193}, {'state': 'running'},
    {'state': []}, {'state': {}}, {'state': None}, {'output': '\ud800'},
    {'failure_code': 'INVENTED_SUCCESS_FAILURE'},
])
def test_untrusted_result_cannot_upgrade_success_or_escape_bounds(tmp_path, change):
    result = fixture(tmp_path)
    result.update(change)
    (tmp_path / 'gpu-control-result.json').write_text(json.dumps(result))
    with pytest.raises(ValueError):
        verify_owner_kaggle_output(tmp_path, artifact_paths=['artifacts/summary.txt'])


@pytest.mark.parametrize('paths', [['../secret'], ['artifacts/../secret'], ['artifacts/summary.txt'] * 2, [{}]])
def test_only_explicit_safe_artifact_paths_are_accepted(tmp_path, paths):
    fixture(tmp_path)
    with pytest.raises(ValueError):
        verify_owner_kaggle_output(tmp_path, artifact_paths=paths)


def test_sm_signal_is_not_independent_proof(tmp_path):
    report = fixture(tmp_path)
    report.update(gpu_activity_seen=True, gpu_usage_evidence='process_sm_observed')
    (tmp_path / 'gpu-control-result.json').write_text(json.dumps(report))
    result = verify_owner_kaggle_output(tmp_path, artifact_paths=['artifacts/summary.txt'])
    assert result['kaggle_process_sm_observed'] is True
    assert result['gpu_used'] is None and result['state'] == 'completed_gpu_unverified'
