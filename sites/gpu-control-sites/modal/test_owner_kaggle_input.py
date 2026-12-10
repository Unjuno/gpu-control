import hashlib
import os
import sys

import pytest

from owner_kaggle_input import read_mounted_source_bundle, run_mounted_owner_source
from owner_source_bundle import build_owner_source_bundle
from test_owner_source_bundle import repository_with_commit


def test_reads_exact_mounted_archive_only_if_digest_matches(tmp_path):
    data = b'private-snapshot'
    (tmp_path / 'source.zip').write_bytes(data)
    assert read_mounted_source_bundle(tmp_path, hashlib.sha256(data).hexdigest()) == data
    with pytest.raises(ValueError, match='source_bundle_digest_mismatch'):
        read_mounted_source_bundle(tmp_path, '0' * 64)


def test_refuses_symlink_and_nonregular_input(tmp_path):
    (tmp_path / 'other').write_bytes(b'private')
    (tmp_path / 'source.zip').symlink_to('other')
    with pytest.raises((ValueError, OSError)):
        read_mounted_source_bundle(tmp_path, hashlib.sha256(b'private').hexdigest())
    (tmp_path / 'source.zip').unlink()
    os.mkfifo(tmp_path / 'source.zip')
    with pytest.raises(ValueError, match='invalid_source_bundle'):
        read_mounted_source_bundle(tmp_path, hashlib.sha256(b'private').hexdigest())


def test_mounted_source_runs_bound_code_and_keeps_output(tmp_path):
    repo, _, git = repository_with_commit(tmp_path)
    (repo / 'train.py').write_text('import os, pathlib; '
        'pathlib.Path(os.environ["GPU_CONTROL_CHECKPOINT_DIR"], "checkpoint.pt").write_bytes(b"ok")\n')
    git('add', 'train.py')
    git('commit', '-qm', 'output')
    bundle = build_owner_source_bundle(repo, git('rev-parse', 'HEAD'))
    dataset = tmp_path / 'dataset'
    dataset.mkdir()
    (dataset / 'source.zip').write_bytes(bundle['archive'])
    output = tmp_path / 'output'
    output.mkdir()
    result = run_mounted_owner_source(dataset, bundle['sha256'], 'train.py', sys.executable,
                                     work_root=tmp_path, checkpoint_dir=output, runtime_seconds=5)
    assert result['state'] == 'succeeded'
    assert (output / 'checkpoint.pt').read_bytes() == b'ok'


def test_mounted_source_never_executes_when_digest_mismatches(tmp_path, monkeypatch):
    (tmp_path / 'source.zip').write_bytes(b'changed')
    def must_not_run(*args, **kwargs):
        pytest.fail('digest mismatch must stop before execution')
    monkeypatch.setattr('owner_kaggle_input.run_owner_source', must_not_run)
    with pytest.raises(ValueError, match='source_bundle_digest_mismatch'):
        run_mounted_owner_source(tmp_path, '0' * 64, 'train.py', sys.executable,
                                 work_root=tmp_path, checkpoint_dir=tmp_path, runtime_seconds=5)
