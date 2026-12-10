import sys

import pytest

from owner_source_bundle import build_owner_source_bundle
from owner_source_runner import run_owner_source
from test_owner_source_bundle import repository_with_commit


def test_runner_executes_only_bound_snapshot_and_scrubs_environment(tmp_path, monkeypatch):
    repo, _, git = repository_with_commit(tmp_path)
    (repo / 'train.py').write_text('import os, pathlib; '
        'pathlib.Path(os.environ["GPU_CONTROL_CHECKPOINT_DIR"], "checkpoint.pt").write_bytes(b"ok"); '
        'print(os.getenv("KAGGLE_API_TOKEN", "absent"))\n')
    git('add', 'train.py')
    git('commit', '-qm', 'updated')
    bundle = build_owner_source_bundle(repo, git('rev-parse', 'HEAD'))
    monkeypatch.setenv('KAGGLE_API_TOKEN', 'not-for-workload')
    output = tmp_path / 'output'
    output.mkdir()
    result = run_owner_source(bundle['archive'], bundle['sha256'], 'train.py', sys.executable,
                              work_root=tmp_path, checkpoint_dir=output, runtime_seconds=5)
    assert result['state'] == 'succeeded'
    assert result['output'].strip() == 'absent'
    assert (output / 'checkpoint.pt').read_bytes() == b'ok'


@pytest.mark.parametrize('entrypoint', ['../train.py', '/tmp/train.py', 'train.py;echo bad', 'missing.py'])
def test_runner_rejects_invalid_or_missing_entrypoint(tmp_path, entrypoint):
    repo, commit, _ = repository_with_commit(tmp_path)
    bundle = build_owner_source_bundle(repo, commit)
    output = tmp_path / 'output'
    output.mkdir()
    with pytest.raises(ValueError, match='invalid_entrypoint'):
        run_owner_source(bundle['archive'], bundle['sha256'], entrypoint, sys.executable,
                         work_root=tmp_path, checkpoint_dir=output, runtime_seconds=5)
