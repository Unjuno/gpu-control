import sys
import time
import json
from types import SimpleNamespace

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


def test_runner_output_fits_central_ledger_limit(tmp_path):
    repo, _, git = repository_with_commit(tmp_path)
    (repo / 'train.py').write_text('print("x" * 10000)\n')
    git('add', 'train.py')
    git('commit', '-qm', 'bounded log')
    bundle = build_owner_source_bundle(repo, git('rev-parse', 'HEAD'))
    output = tmp_path / 'output'
    output.mkdir()
    result = run_owner_source(bundle['archive'], bundle['sha256'], 'train.py', sys.executable,
                              work_root=tmp_path, checkpoint_dir=output, runtime_seconds=5)
    assert result['state'] == 'succeeded'
    assert len(result['output'].encode('utf-8')) == 8192
    assert result['output_truncated'] is True


def test_arguments_are_literal_and_output_placeholder_is_run_scoped(tmp_path):
    repo, _, git = repository_with_commit(tmp_path)
    (repo / 'train.py').write_text('import json,sys,pathlib; pathlib.Path(sys.argv[1],"argv.json").write_text(json.dumps(sys.argv[2:]))\n')
    git('add','train.py'); git('commit','-qm','arguments')
    bundle=build_owner_source_bundle(repo,git('rev-parse','HEAD'))
    output=tmp_path/'output'; output.mkdir()
    injected='$(touch should-not-exist)'
    result=run_owner_source(bundle['archive'],bundle['sha256'],'train.py',sys.executable,
        work_root=tmp_path,checkpoint_dir=output,runtime_seconds=5,arguments=['{output_dir}','--steps','3',injected])
    assert result['state']=='succeeded'
    assert json.loads((output/'argv.json').read_text())==['--steps','3',injected]
    assert not (tmp_path/'should-not-exist').exists()
    with pytest.raises(ValueError,match='invalid_input_checkpoint'):
        run_owner_source(bundle['archive'],bundle['sha256'],'train.py',sys.executable,
            work_root=tmp_path,checkpoint_dir=output,runtime_seconds=5,arguments=['{input_checkpoint}'])
    for bad in [['x\ny'],['x'*257],['']]:
        with pytest.raises(ValueError,match='invalid_command'):
            run_owner_source(bundle['archive'],bundle['sha256'],'train.py',sys.executable,
                work_root=tmp_path,checkpoint_dir=output,runtime_seconds=5,arguments=bad)


def test_explicit_source_pythonpath_supports_src_layout_without_external_paths(tmp_path):
    repo, _, git=repository_with_commit(tmp_path)
    (repo/'src'/'example').mkdir(parents=True)
    (repo/'src'/'example'/'__init__.py').write_text('VALUE = 42\n')
    (repo/'train.py').write_text('import example; print(example.VALUE)\n')
    git('add','.'); git('commit','-qm','src layout')
    bundle=build_owner_source_bundle(repo,git('rev-parse','HEAD'))
    output=tmp_path/'output'; output.mkdir()
    result=run_owner_source(bundle['archive'],bundle['sha256'],'train.py',sys.executable,
        work_root=tmp_path,checkpoint_dir=output,runtime_seconds=5,pythonpath=['src'])
    assert result['state']=='succeeded' and result['output'].strip()=='42'
    for paths in [['../outside'],['/tmp'],['src:outside'],['missing'],['src','src']]:
        with pytest.raises(ValueError,match='invalid_pythonpath'):
            run_owner_source(bundle['archive'],bundle['sha256'],'train.py',sys.executable,
                work_root=tmp_path,checkpoint_dir=output,runtime_seconds=5,pythonpath=paths)


def test_module_entrypoint_runs_relative_imports_and_rejects_other_targets(tmp_path):
    repo, _, git=repository_with_commit(tmp_path)
    (repo/'src'/'example').mkdir(parents=True)
    (repo/'src'/'example'/'__init__.py').write_text('')
    (repo/'src'/'example'/'config.py').write_text('VALUE = 42\n')
    (repo/'src'/'example'/'train.py').write_text('from .config import VALUE; print(VALUE)\n')
    git('add','.'); git('commit','-qm','module entrypoint')
    bundle=build_owner_source_bundle(repo,git('rev-parse','HEAD'))
    output=tmp_path/'output'; output.mkdir()
    kwargs=dict(work_root=tmp_path,checkpoint_dir=output,runtime_seconds=5,pythonpath=['src'])
    result=run_owner_source(bundle['archive'],bundle['sha256'],'src/example/train.py',sys.executable,
                            entrypoint_module='example.train',**kwargs)
    assert result['state']=='succeeded' and result['output'].strip()=='42'
    for module in ['example.config', '../outside', 'example.train;exit', 'os']:
        with pytest.raises(ValueError,match='invalid_entrypoint_module'):
            run_owner_source(bundle['archive'],bundle['sha256'],'src/example/train.py',sys.executable,
                             entrypoint_module=module,**kwargs)
    (repo/'example.py').write_text('raise RuntimeError("must not be imported")\n')
    git('add','example.py'); git('commit','-qm','shadow module')
    shadowed=build_owner_source_bundle(repo,git('rev-parse','HEAD'))
    with pytest.raises(ValueError,match='invalid_entrypoint_module'):
        run_owner_source(shadowed['archive'],shadowed['sha256'],'src/example/train.py',sys.executable,
                         entrypoint_module='example.train',**kwargs)


def test_evaluation_receives_input_checkpoint_separately_from_output(tmp_path):
    repo, _, git = repository_with_commit(tmp_path)
    (repo / 'train.py').write_text('import os, pathlib; '
        'p = pathlib.Path(os.environ["GPU_CONTROL_INPUT_CHECKPOINT"]); '
        'assert p.read_bytes() == b"model"; '
        'pathlib.Path(os.environ["GPU_CONTROL_CHECKPOINT_DIR"], "metrics.json").write_text("{}")\n')
    git('add', 'train.py')
    git('commit', '-qm', 'evaluation input')
    bundle = build_owner_source_bundle(repo, git('rev-parse', 'HEAD'))
    output = tmp_path / 'output'
    output.mkdir()
    checkpoint = tmp_path / 'checkpoint.pt'
    checkpoint.write_bytes(b'model')
    result = run_owner_source(bundle['archive'], bundle['sha256'], 'train.py', sys.executable,
                              work_root=tmp_path, checkpoint_dir=output, runtime_seconds=5,
                              input_checkpoint=checkpoint)
    assert result['state'] == 'succeeded'
    assert checkpoint.read_bytes() == b'model'
    assert (output / 'metrics.json').read_text() == '{}'
    link = tmp_path / 'checkpoint-link'
    link.symlink_to(checkpoint)
    with pytest.raises(ValueError, match='invalid_input_checkpoint'):
        run_owner_source(bundle['archive'], bundle['sha256'], 'train.py', sys.executable,
                         work_root=tmp_path, checkpoint_dir=output, runtime_seconds=5, input_checkpoint=link)
    inside = output / 'input.pt'
    inside.write_bytes(b'model')
    with pytest.raises(ValueError, match='invalid_input_checkpoint'):
        run_owner_source(bundle['archive'], bundle['sha256'], 'train.py', sys.executable,
                         work_root=tmp_path, checkpoint_dir=output, runtime_seconds=5, input_checkpoint=inside)


@pytest.mark.parametrize('entrypoint', ['../train.py', '/tmp/train.py', 'train.py;echo bad', 'missing.py'])
def test_runner_rejects_invalid_or_missing_entrypoint(tmp_path, entrypoint):
    repo, commit, _ = repository_with_commit(tmp_path)
    bundle = build_owner_source_bundle(repo, commit)
    output = tmp_path / 'output'
    output.mkdir()
    with pytest.raises(ValueError, match='invalid_entrypoint'):
        run_owner_source(bundle['archive'], bundle['sha256'], entrypoint, sys.executable,
                         work_root=tmp_path, checkpoint_dir=output, runtime_seconds=5)


def test_runner_does_not_start_after_source_extraction_consumes_deadline(tmp_path, monkeypatch):
    import owner_source_runner as runner
    repo, commit, _ = repository_with_commit(tmp_path)
    bundle = build_owner_source_bundle(repo, commit)
    output = tmp_path / 'output'
    output.mkdir()
    clock = SimpleNamespace(now=time.monotonic())
    start = clock.now
    monkeypatch.setattr(runner, 'time', SimpleNamespace(monotonic=lambda: clock.now), raising=False)
    original_extract = runner.extract_owner_source_bundle
    def slow_extract(*args, **kwargs):
        original_extract(*args, **kwargs)
        clock.now = start + 10.0
    monkeypatch.setattr(runner, 'extract_owner_source_bundle', slow_extract)
    monkeypatch.setattr(runner, 'run_command', lambda *a, **kw: pytest.fail('must not start after deadline'))
    with pytest.raises(TimeoutError, match='owner_source_runtime_expired'):
        run_owner_source(bundle['archive'], bundle['sha256'], 'train.py', sys.executable,
                         work_root=tmp_path, checkpoint_dir=output, runtime_seconds=5)
