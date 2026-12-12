import hashlib
import json
import os
import sys
import zipfile

import pytest

from owner_kaggle_input import (read_mounted_source_bundle, run_mounted_owner_source,
                                copy_mounted_wheelhouse, resolve_owner_dataset_mount,
                                collect_owner_outputs)
from owner_source_bundle import build_owner_source_bundle
from test_owner_source_bundle import repository_with_commit


@pytest.mark.parametrize('layout', ['{slug}', '{owner}/{slug}', 'datasets/{owner}/{slug}'])
def test_resolves_known_kaggle_dataset_mounts(tmp_path, layout):
    slug = 'gc-source-' + 'a' * 32
    expected = tmp_path / layout.format(owner='example', slug=slug)
    expected.mkdir(parents=True)
    assert resolve_owner_dataset_mount(tmp_path, owner='example', run_id='a' * 32) == expected


def test_rejects_missing_ambiguous_or_linked_dataset_mount(tmp_path):
    slug = 'gc-source-' + 'a' * 32
    with pytest.raises(ValueError, match='dataset_mount_unavailable'):
        resolve_owner_dataset_mount(tmp_path, owner='example', run_id='a' * 32)
    (tmp_path / slug).mkdir()
    (tmp_path / 'example' / slug).mkdir(parents=True)
    with pytest.raises(ValueError, match='dataset_mount_ambiguous'):
        resolve_owner_dataset_mount(tmp_path, owner='example', run_id='a' * 32)
    (tmp_path / 'example' / slug).rmdir()
    (tmp_path / 'example' / slug).symlink_to(tmp_path / slug, target_is_directory=True)
    with pytest.raises(ValueError, match='dataset_mount_invalid'):
        resolve_owner_dataset_mount(tmp_path, owner='example', run_id='a' * 32)


def test_rejects_unsafe_mount_identity(tmp_path):
    with pytest.raises(ValueError):
        resolve_owner_dataset_mount(tmp_path, owner='../example', run_id='a' * 32)


def test_missing_metrics_fails_but_preserves_checkpoint_identity(tmp_path):
    (tmp_path / 'checkpoint.pt').write_bytes(b'partial')
    result = collect_owner_outputs({'state': 'succeeded'}, tmp_path, [])
    assert result['state'] == 'failed' and result['failure_code'] == 'TRAINING_METRICS_MISSING'
    assert result['checkpoint']['sha256'] == hashlib.sha256(b'partial').hexdigest()


def test_invalid_artifact_is_not_reported_and_checkpoint_is_retained(tmp_path):
    (tmp_path / 'checkpoint.pt').write_bytes(b'checkpoint')
    (tmp_path / 'metrics.json').write_text('{"loss": 1.0}')
    (tmp_path / 'artifacts').mkdir()
    (tmp_path / 'artifacts' / 'result.txt').symlink_to(tmp_path / 'checkpoint.pt')
    result = collect_owner_outputs({'state': 'succeeded'}, tmp_path, ['artifacts/result.txt'])
    assert result['state'] == 'failed' and result['failure_code'] == 'TRAINING_OUTPUT_INVALID'
    assert result['artifacts'] == []
    assert result['checkpoint']['sha256'] == hashlib.sha256(b'checkpoint').hexdigest()


def test_timeout_is_classified_and_partial_checkpoint_remains_available(tmp_path):
    (tmp_path / 'checkpoint.pt').write_bytes(b'partial')
    result = collect_owner_outputs({'state': 'timeout', 'exit_code': -9}, tmp_path, [])
    assert result['state'] == 'failed' and result['failure_code'] == 'TRAINING_RUNTIME_LIMIT'
    assert result['exit_code'] is None
    assert result['checkpoint']['sha256'] == hashlib.sha256(b'partial').hexdigest()


def test_missing_checkpoint_cannot_be_recorded_as_success(tmp_path):
    (tmp_path / 'metrics.json').write_text('{"loss": 1.0}')
    result = collect_owner_outputs({'state': 'succeeded', 'exit_code': 0}, tmp_path, [])
    assert result['state'] == 'failed' and result['failure_code'] == 'TRAINING_CHECKPOINT_MISSING'


def test_declared_checkpoint_name_is_recovered_without_changing_result_contract(tmp_path):
    (tmp_path / 'metrics.json').write_text('{"loss": 0.5}')
    (tmp_path / 'saved').mkdir()
    (tmp_path / 'saved' / 'model.bin').write_bytes(b'model weights')
    result = collect_owner_outputs({'state': 'succeeded', 'exit_code': 0}, tmp_path, [],
        declared_outputs=['metrics.json', 'checkpoint/saved/model.bin'])
    assert result['state'] == 'succeeded'
    assert result['checkpoint']['filename'] == 'checkpoint.pt'
    assert result['checkpoint']['sha256'] == hashlib.sha256(b'model weights').hexdigest()
    assert (tmp_path / 'checkpoint.pt').read_bytes() == b'model weights'


def test_declared_checkpoints_do_not_follow_links_or_guess_between_files(tmp_path):
    (tmp_path / 'metrics.json').write_text('{"loss": 0.5}')
    (tmp_path / 'first.bin').write_bytes(b'first')
    (tmp_path / 'second.bin').write_bytes(b'second')
    result = collect_owner_outputs({'state': 'succeeded', 'exit_code': 0}, tmp_path, [],
        declared_outputs=['metrics.json', 'checkpoint/first.bin', 'checkpoint/second.bin'])
    assert result['failure_code'] == 'TRAINING_OUTPUT_INVALID'
    assert not (tmp_path / 'checkpoint.pt').exists()
    (tmp_path / 'link.bin').symlink_to(tmp_path / 'first.bin')
    result = collect_owner_outputs({'state': 'succeeded', 'exit_code': 0}, tmp_path, [],
        declared_outputs=['metrics.json', 'checkpoint/link.bin'])
    assert result['failure_code'] == 'TRAINING_OUTPUT_INVALID'
    assert not (tmp_path / 'checkpoint.pt').exists()


def test_declared_checkpoint_conflicts_with_existing_standard_checkpoint(tmp_path):
    (tmp_path / 'metrics.json').write_text('{"loss": 0.5}')
    (tmp_path / 'checkpoint.pt').write_bytes(b'old')
    (tmp_path / 'best.safetensors').write_bytes(b'best')
    result = collect_owner_outputs({'state': 'succeeded', 'exit_code': 0}, tmp_path, [],
        declared_outputs=['metrics.json', 'checkpoint/best.safetensors'])
    assert result['failure_code'] == 'TRAINING_OUTPUT_INVALID'
    assert result['checkpoint'] is None
    assert (tmp_path / 'checkpoint.pt').read_bytes() == b'old'
    (tmp_path / 'best.safetensors').unlink()
    result = collect_owner_outputs({'state': 'succeeded', 'exit_code': 0}, tmp_path, [],
        declared_outputs=['metrics.json', 'checkpoint/best.safetensors'])
    assert result['failure_code'] == 'TRAINING_OUTPUT_INVALID'
    assert result['checkpoint'] is None
    result = collect_owner_outputs({'state': 'succeeded', 'exit_code': 0}, tmp_path, [],
        declared_outputs=['metrics.json', 'checkpoints', 'checkpoints/best.safetensors'])
    assert result['failure_code'] == 'TRAINING_OUTPUT_INVALID'
    assert result['checkpoint'] is None


def test_signaled_process_has_bounded_failure_code(tmp_path):
    result = collect_owner_outputs({'state': 'failed', 'exit_code': -9}, tmp_path, [])
    assert result['exit_code'] is None and result['failure_code'] == 'TRAINING_PROCESS_SIGNALED'


def test_reads_exact_mounted_archive_only_if_digest_matches(tmp_path):
    data = b'private-snapshot'
    (tmp_path / 'source.zip').write_bytes(data)
    assert read_mounted_source_bundle(tmp_path, hashlib.sha256(data).hexdigest()) == data
    with pytest.raises(ValueError, match='source_bundle_digest_mismatch'):
        read_mounted_source_bundle(tmp_path, '0' * 64)


def test_reads_new_provider_bundle_and_rejects_ambiguous_legacy_copy(tmp_path):
    data=b'private-snapshot'
    (tmp_path/'source.gcbundle').write_bytes(data)
    assert read_mounted_source_bundle(tmp_path,hashlib.sha256(data).hexdigest())==data
    (tmp_path/'source.zip').write_bytes(data)
    with pytest.raises(ValueError,match='invalid_source_bundle'):
        read_mounted_source_bundle(tmp_path,hashlib.sha256(data).hexdigest())
    with pytest.raises(ValueError,match='invalid_wheelhouse'):
        copy_mounted_wheelhouse(tmp_path,hashlib.sha256(b'').hexdigest(),tmp_path/'wheels')


def test_refuses_symlink_and_nonregular_input(tmp_path):
    (tmp_path / 'other').write_bytes(b'private')
    (tmp_path / 'source.zip').symlink_to('other')
    with pytest.raises((ValueError, OSError)):
        read_mounted_source_bundle(tmp_path, hashlib.sha256(b'private').hexdigest())
    (tmp_path / 'source.zip').unlink()
    os.mkfifo(tmp_path / 'source.zip')
    with pytest.raises(ValueError, match='invalid_source_bundle'):
        read_mounted_source_bundle(tmp_path, hashlib.sha256(b'private').hexdigest())


@pytest.mark.parametrize('checkpoint_name', ['checkpoint.pt', 'model.bin'])
@pytest.mark.parametrize('module_mode', [False, True])
def test_mounted_source_runs_bound_code_and_keeps_output(tmp_path, checkpoint_name, module_mode):
    repo, _, git = repository_with_commit(tmp_path)
    dataset = tmp_path / 'dataset'
    dataset.mkdir()
    wheel = dataset / 'fixture-1.0-py3-none-any.whl'
    with zipfile.ZipFile(wheel, 'w') as z:
        z.writestr('fixture/__init__.py', 'VALUE = 42\n')
        z.writestr('fixture-1.0.dist-info/METADATA', 'Metadata-Version: 2.1\nName: fixture\nVersion: 1.0\n')
        z.writestr('fixture-1.0.dist-info/WHEEL', 'Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n')
        z.writestr('fixture-1.0.dist-info/RECORD', '')
    wheel_sha = hashlib.sha256(wheel.read_bytes()).hexdigest()
    lock = f'fixture==1.0 --hash=sha256:{wheel_sha}\n'.encode()
    (repo / 'requirements.lock').write_bytes(lock)
    (repo / '.gpu-control').mkdir()
    manifest = {'schema_version': 1, 'task': 'train', 'entrypoint': 'train.py',
                'python_version': f'{sys.version_info.major}.{sys.version_info.minor}',
                'dependencies_lock': 'requirements.lock', 'gpu_profiles': ['T4'],
                'outputs': ['metrics.json', f'checkpoint/{checkpoint_name}', 'artifacts/summary.txt']}
    if module_mode:
        manifest.update(entrypoint='src/example/train.py', entrypoint_module='example.train', pythonpath=['src'],
                        dependencies_lock='.gpu-control/generated-requirements.lock')
        (repo/'src'/'example').mkdir(parents=True)
        (repo/'src'/'example'/'__init__.py').write_text('')
        (repo/'src'/'example'/'config.py').write_text('VALUE = 42\n')
    manifest_bytes = json.dumps(manifest).encode()
    (repo / '.gpu-control' / 'experiment.json').write_bytes(b'{"original":true}' if module_mode else manifest_bytes)
    if module_mode:
        (repo / '.gpu-control' / 'generated-requirements.lock').write_text('original lock')
    target = repo / manifest['entrypoint']
    target.write_text(('from .config import VALUE; ' if module_mode else 'import fixture; VALUE = fixture.VALUE; ') + 'import os, pathlib; '
        'p=pathlib.Path(os.environ["GPU_CONTROL_CHECKPOINT_DIR"]); '
        f'(p / {checkpoint_name!r}).write_text(str(VALUE)); '
        '(p / "metrics.json").write_text("{\\"loss\\": 0.5}"); '
        '(p / "artifacts").mkdir(); (p / "artifacts/summary.txt").write_text("complete")\n')
    git('add', '.', 'requirements.lock', '.gpu-control')
    git('commit', '-qm', 'output')
    overlay = {'manifest_json':manifest_bytes.decode(), 'lock_text':lock.decode()} if module_mode else None
    bundle = build_owner_source_bundle(repo, git('rev-parse', 'HEAD'), overlay=overlay)
    if module_mode:
        assert (repo / '.gpu-control' / 'experiment.json').read_bytes() == b'{"original":true}'
        assert (repo / '.gpu-control' / 'generated-requirements.lock').read_text() == 'original lock'
    (dataset / 'source.zip').write_bytes(bundle['archive'])
    output = tmp_path / 'output'
    output.mkdir()
    result = run_mounted_owner_source(dataset, bundle['sha256'], manifest['entrypoint'],
        manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
        lock_sha256=hashlib.sha256(lock).hexdigest(), wheelhouse_sha256=hashlib.sha256(wheel_sha.encode()).hexdigest(),
        work_root=tmp_path, checkpoint_dir=output, runtime_seconds=60)
    assert result['state'] == 'succeeded'
    assert (output / 'checkpoint.pt').read_bytes() == b'42'
    assert result['checkpoint']['sha256'] == hashlib.sha256(b'42').hexdigest()
    assert result['metrics']['values'] == {'loss': 0.5}
    assert result['artifacts'][0]['path'] == 'artifacts/summary.txt'
    assert result['artifacts'][0]['sha256'] == hashlib.sha256(b'complete').hexdigest()


def test_mounted_source_never_executes_when_digest_mismatches(tmp_path, monkeypatch):
    (tmp_path / 'source.zip').write_bytes(b'changed')
    def must_not_run(*args, **kwargs):
        pytest.fail('digest mismatch must stop before execution')
    monkeypatch.setattr('owner_kaggle_input.run_owner_source', must_not_run)
    with pytest.raises(ValueError, match='source_bundle_digest_mismatch'):
        run_mounted_owner_source(tmp_path, '0' * 64, 'train.py', manifest_sha256='0' * 64,
            lock_sha256='0' * 64, wheelhouse_sha256='0' * 64,
            work_root=tmp_path, checkpoint_dir=tmp_path, runtime_seconds=60)


def test_mounted_wheelhouse_is_bounded_and_digest_verified(tmp_path):
    dataset = tmp_path / 'dataset'
    dataset.mkdir()
    (dataset / 'source.zip').write_bytes(b'source')
    (dataset / 'example-1-py3-none-any.whl').write_bytes(b'wheel')
    digest = hashlib.sha256(hashlib.sha256(b'wheel').hexdigest().encode()).hexdigest()
    copy_mounted_wheelhouse(dataset, digest, tmp_path / 'verified')
    assert (tmp_path / 'verified' / 'example-1-py3-none-any.whl').read_bytes() == b'wheel'
    with pytest.raises(ValueError, match='wheelhouse_digest_mismatch'):
        copy_mounted_wheelhouse(dataset, '0' * 64, tmp_path / 'bad')
    assert not (tmp_path / 'bad').exists()


def test_mounted_wheelhouse_rejects_symlink_and_overflow(tmp_path, monkeypatch):
    dataset = tmp_path / 'dataset'
    dataset.mkdir()
    (tmp_path / 'other').write_bytes(b'wheel')
    wheel = dataset / 'example-1-py3-none-any.whl'
    wheel.symlink_to(tmp_path / 'other')
    with pytest.raises((ValueError, OSError)):
        copy_mounted_wheelhouse(dataset, '0' * 64, tmp_path / 'bad-link')
    assert not (tmp_path / 'bad-link').exists()
    wheel.unlink()
    wheel.write_bytes(b'wheel')
    monkeypatch.setattr('owner_kaggle_input.MAX_WHEELHOUSE_BYTES', 1)
    with pytest.raises(ValueError, match='wheelhouse_too_large'):
        copy_mounted_wheelhouse(dataset, '0' * 64, tmp_path / 'bad-size')
    assert not (tmp_path / 'bad-size').exists()


def test_wrong_mounted_wheel_never_installs_or_executes_user_code(tmp_path, monkeypatch):
    dataset = tmp_path / 'dataset'
    dataset.mkdir()
    (dataset / 'source.zip').write_bytes(b'source')
    (dataset / 'example-1-py3-none-any.whl').write_bytes(b'tampered-wheel')
    manifest = {'schema_version': 1, 'task': 'evaluate', 'entrypoint': 'train.py',
        'python_version': f'{sys.version_info.major}.{sys.version_info.minor}',
        'dependencies_lock': 'requirements.lock', 'outputs': ['metrics.json', 'checkpoint/checkpoint.pt']}
    manifest_bytes = json.dumps(manifest).encode()
    lock = ('example==1.0 --hash=sha256:' + 'c' * 64 + '\n').encode()
    def extract(_archive, _digest, destination, **_kwargs):
        destination.mkdir()
        (destination / '.gpu-control').mkdir()
        (destination / '.gpu-control/experiment.json').write_bytes(manifest_bytes)
        (destination / 'requirements.lock').write_bytes(lock)
    monkeypatch.setattr('owner_kaggle_input.extract_owner_source_bundle', extract)
    monkeypatch.setattr('owner_kaggle_input.install_locked_dependencies', lambda *a, **k: pytest.fail('must not install'))
    monkeypatch.setattr('owner_kaggle_input.run_owner_source', lambda *a, **k: pytest.fail('must not execute'))
    with pytest.raises(ValueError, match='wheelhouse_digest_mismatch'):
        run_mounted_owner_source(dataset, hashlib.sha256(b'source').hexdigest(), 'train.py',
            manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(), lock_sha256=hashlib.sha256(lock).hexdigest(),
            wheelhouse_sha256='0' * 64, work_root=tmp_path, checkpoint_dir=tmp_path, runtime_seconds=60)


def test_only_explicit_evaluation_mode_allows_missing_checkpoint(tmp_path):
    from owner_kaggle_input import collect_owner_outputs
    (tmp_path / 'metrics.json').write_text('{"loss":0.25}')
    result = {'state':'succeeded', 'exit_code':0}
    assert collect_owner_outputs(result, tmp_path, [], require_checkpoint=True)['failure_code'] == 'TRAINING_CHECKPOINT_MISSING'
    evaluation = collect_owner_outputs(result, tmp_path, [], require_checkpoint=False)
    assert evaluation['state'] == 'succeeded' and evaluation['checkpoint'] is None
    assert evaluation['metrics']['values'] == {'loss':0.25}


def test_explicit_evaluation_can_run_without_checkpoint_but_train_cannot(tmp_path):
    repo, _, git = repository_with_commit(tmp_path)
    dataset = tmp_path / 'dataset'; dataset.mkdir()
    wheel = dataset / 'fixture-1.0-py3-none-any.whl'
    with zipfile.ZipFile(wheel, 'w') as z:
        z.writestr('fixture/__init__.py', 'VALUE = 42\n')
        z.writestr('fixture-1.0.dist-info/METADATA', 'Metadata-Version: 2.1\nName: fixture\nVersion: 1.0\n')
        z.writestr('fixture-1.0.dist-info/WHEEL', 'Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n')
        z.writestr('fixture-1.0.dist-info/RECORD', '')
    wheel_sha = hashlib.sha256(wheel.read_bytes()).hexdigest()
    lock = f'fixture==1.0 --hash=sha256:{wheel_sha}\n'.encode()
    manifest = {'schema_version':1, 'task':'evaluate', 'entrypoint':'train.py',
        'python_version':f'{sys.version_info.major}.{sys.version_info.minor}',
        'dependencies_lock':'requirements.lock', 'gpu_profiles':['T4'], 'outputs':['metrics.json']}
    (repo/'.gpu-control').mkdir(); (repo/'requirements.lock').write_bytes(lock)
    (repo/'train.py').write_text('import os,pathlib,fixture; '
        'p=pathlib.Path(os.environ["GPU_CONTROL_CHECKPOINT_DIR"]); (p / "metrics.json").write_text(\'{"score":42}\')\n')
    def run():
        raw=json.dumps(manifest).encode(); (repo/'.gpu-control/experiment.json').write_bytes(raw)
        git('add','train.py','requirements.lock','.gpu-control'); git('commit','-qm',manifest['task'])
        bundle=build_owner_source_bundle(repo,git('rev-parse','HEAD'))
        (dataset/'source.zip').write_bytes(bundle['archive'])
        out=tmp_path/('output-'+manifest['task']); out.mkdir()
        return run_mounted_owner_source(dataset,bundle['sha256'],'train.py',
            manifest_sha256=hashlib.sha256(raw).hexdigest(),lock_sha256=hashlib.sha256(lock).hexdigest(),
            wheelhouse_sha256=hashlib.sha256(wheel_sha.encode()).hexdigest(),work_root=tmp_path,
            checkpoint_dir=out,runtime_seconds=60,allow_evaluation_without_checkpoint=True)
    result=run()
    assert result['state']=='succeeded' and result['checkpoint'] is None
    assert result['metrics']['values']=={'score':42}
    manifest['task']='train'
    with pytest.raises(ValueError,match='invalid_evaluation_mode'): run()


@pytest.mark.parametrize('package', ['pip', 'wheel'])
def test_provider_runtime_package_is_version_checked_before_owner_code(tmp_path, package):
    import ensurepip
    import subprocess
    if package == 'wheel':
        try:
            provider_version = subprocess.check_output([sys._base_executable, '-I', '-c',
                'import importlib.metadata as m; print(m.version("wheel"))'], stderr=subprocess.DEVNULL, text=True).strip()
        except subprocess.CalledProcessError:
            pytest.skip('base interpreter has no provider wheel package')
    else:
        # A new venv installs pip from ensurepip, which may differ from an
        # already-upgraded pip in the parent interpreter or CI runner.
        provider_version = ensurepip.version()
    repo, _, git = repository_with_commit(tmp_path)
    dataset = tmp_path / 'dataset'; dataset.mkdir()
    lock = b'# only the provider runtime package is used\n'
    manifest = {'schema_version': 1, 'task': 'train', 'entrypoint': 'train.py',
        'python_version': f'{sys.version_info.major}.{sys.version_info.minor}',
        'dependencies_lock': 'requirements.lock', 'gpu_profiles': ['T4'],
        'outputs': ['metrics.json', 'checkpoints'], 'kaggle_runtime_packages': {package: provider_version}}
    (repo / '.gpu-control').mkdir(); (repo / 'requirements.lock').write_bytes(lock)
    (repo / 'train.py').write_text(f'import os,pathlib,{package}; p=pathlib.Path(os.environ["GPU_CONTROL_CHECKPOINT_DIR"]); '
        '(p / "metrics.json").write_text(\'{"score":42}\'); (p / "checkpoint.pt").write_bytes(b"ok")\n')
    def run():
        raw = json.dumps(manifest).encode(); (repo / '.gpu-control/experiment.json').write_bytes(raw)
        git('add', 'train.py', 'requirements.lock', '.gpu-control'); git('commit', '-qm', manifest['kaggle_runtime_packages'][package])
        bundle = build_owner_source_bundle(repo, git('rev-parse', 'HEAD'))
        (dataset / 'source.zip').write_bytes(bundle['archive'])
        output = tmp_path / ('output-' + str(len(list(tmp_path.glob('output-*'))))); output.mkdir()
        return run_mounted_owner_source(dataset, bundle['sha256'], 'train.py',
            manifest_sha256=hashlib.sha256(raw).hexdigest(), lock_sha256=hashlib.sha256(lock).hexdigest(),
            wheelhouse_sha256=hashlib.sha256(b'').hexdigest(), work_root=tmp_path,
            checkpoint_dir=output, runtime_seconds=60)
    result = run()
    assert result['state'] == 'succeeded' and result['metrics']['values'] == {'score': 42}
    manifest['kaggle_runtime_packages'][package] = '0.0.0'
    with pytest.raises(ValueError, match='kaggle_runtime_package_version_mismatch'):
        run()
    assert not list((tmp_path / 'output-1').iterdir())
    manifest['kaggle_runtime_packages'][package] = provider_version
    manifest['python_version'] = '0.0'
    with pytest.raises(ValueError, match='kaggle_python_version_mismatch'):
        run()
    assert not list((tmp_path / 'output-2').iterdir())


def test_plan_selected_runtime_package_remains_in_original_lock_with_extra_wheel(tmp_path):
    import ensurepip
    repo, _, git = repository_with_commit(tmp_path)
    dataset = tmp_path / 'dataset'; dataset.mkdir()
    wheel = dataset / 'fixture-1.0-py3-none-any.whl'
    with zipfile.ZipFile(wheel, 'w') as z:
        z.writestr('fixture/__init__.py', 'VALUE = 42\n')
        z.writestr('fixture-1.0.dist-info/METADATA', 'Metadata-Version: 2.1\nName: fixture\nVersion: 1.0\n')
        z.writestr('fixture-1.0.dist-info/WHEEL', 'Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n')
        z.writestr('fixture-1.0.dist-info/RECORD', '')
    wheel_sha = hashlib.sha256(wheel.read_bytes()).hexdigest()
    lock = (f'pip=={ensurepip.version()} --hash=sha256:{"a" * 64}\n'
            f'fixture==1.0 --hash=sha256:{wheel_sha}\n').encode()
    manifest = {'schema_version':1, 'task':'train', 'entrypoint':'train.py',
        'python_version':f'{sys.version_info.major}.{sys.version_info.minor}',
        'dependencies_lock':'requirements.lock', 'gpu_profiles':['T4'],
        'outputs':['metrics.json','checkpoints']}
    (repo / '.gpu-control').mkdir(); (repo / 'requirements.lock').write_bytes(lock)
    (repo / 'train.py').write_text('import os,pathlib,fixture; p=pathlib.Path(os.environ["GPU_CONTROL_CHECKPOINT_DIR"]); '
        '(p / "checkpoint.pt").write_bytes(b"ok"); (p / "metrics.json").write_text(\'{"score":42}\')\n')
    raw = json.dumps(manifest).encode(); (repo / '.gpu-control/experiment.json').write_bytes(raw)
    git('add','train.py','requirements.lock','.gpu-control'); git('commit','-qm','runtime package')
    bundle = build_owner_source_bundle(repo, git('rev-parse','HEAD'))
    (dataset / 'source.zip').write_bytes(bundle['archive'])
    output = tmp_path / 'output'; output.mkdir()
    result = run_mounted_owner_source(dataset, bundle['sha256'], 'train.py',
        manifest_sha256=hashlib.sha256(raw).hexdigest(), lock_sha256=hashlib.sha256(lock).hexdigest(),
        wheelhouse_sha256=hashlib.sha256(wheel_sha.encode()).hexdigest(), work_root=tmp_path,
        checkpoint_dir=output, runtime_seconds=60,
        kaggle_runtime_selection={'names':['pip'],'packages':{'pip':ensurepip.version()}})
    assert result['state'] == 'succeeded' and result['metrics']['values'] == {'score':42}
    assert (repo / 'requirements.lock').read_bytes() == lock
    bad = tmp_path / 'bad-output'; bad.mkdir()
    with pytest.raises(ValueError, match='kaggle_runtime_lock_version_mismatch'):
        run_mounted_owner_source(dataset, bundle['sha256'], 'train.py',
            manifest_sha256=hashlib.sha256(raw).hexdigest(), lock_sha256=hashlib.sha256(lock).hexdigest(),
            wheelhouse_sha256=hashlib.sha256(wheel_sha.encode()).hexdigest(), work_root=tmp_path,
            checkpoint_dir=bad, runtime_seconds=60,
            kaggle_runtime_selection={'names':['pip'],'packages':{'pip':'0.0.0'}})
    assert not list(bad.iterdir())
