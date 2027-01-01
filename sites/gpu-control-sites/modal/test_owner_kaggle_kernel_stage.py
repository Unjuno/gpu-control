import ast
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from owner_kaggle_kernel_stage import MODULES, stage_owner_kernel
from owner_kaggle_output_verify import verify_owner_kaggle_output
from owner_source_bundle import build_owner_source_bundle
from test_owner_source_bundle import repository_with_commit


def plan():
    return dict(owner='example', run_id='a' * 32, accelerator='NvidiaTeslaT4',
                source_sha256='a' * 64, manifest_sha256='b' * 64, lock_sha256='c' * 64,
                wheelhouse_sha256='d' * 64, entrypoint='train.py', runtime_seconds=60)


def test_kernel_stage_is_private_offline_bound_and_deterministic(tmp_path):
    first = stage_owner_kernel(tmp_path / 'first', **plan())
    second = stage_owner_kernel(tmp_path / 'second', **plan())
    assert first == second
    script = (tmp_path / 'first' / 'runner.py').read_text()
    assert script == (tmp_path / 'second' / 'runner.py').read_text()
    ast.parse(script)
    metadata = json.loads((tmp_path / 'first' / 'kernel-metadata.json').read_text())
    assert metadata['is_private'] is True and metadata['enable_internet'] is False
    assert metadata['dataset_sources'] == ['example/gc-source-' + 'a' * 32]
    assert first['kernel_id'] == metadata['id']
    assert all((Path(__file__).parent / name).is_file() for name in MODULES)


@pytest.mark.parametrize('change', [
    {'entrypoint': '../secret.py'}, {'source_sha256': 'bad'}, {'runtime_seconds': 3601},
    {'run_id': '../other'}, {'entrypoint': 'train.py\nprint(1)'},
])
def test_invalid_plan_does_not_create_staging(tmp_path, change):
    args = {**plan(), **change}
    with pytest.raises(ValueError):
        stage_owner_kernel(tmp_path / 'bad', **args)
    assert not (tmp_path / 'bad').exists()


@pytest.mark.parametrize('layout', ['{slug}', '{owner}/{slug}', 'datasets/{owner}/{slug}'])
@pytest.mark.parametrize('task', ['train', 'evaluate'])
@pytest.mark.parametrize('selected_runtime', [False, True])
def test_generated_script_runs_bound_source_from_isolated_worker_bundle(tmp_path, layout, task, selected_runtime):
    import ensurepip
    repo, _, git = repository_with_commit(tmp_path)
    input_root = tmp_path / 'input'
    dataset = input_root / layout.format(owner='example', slug='gc-source-' + 'a' * 32)
    dataset.mkdir(parents=True)
    wheel = dataset / 'fixture-1.0-py3-none-any.whl'
    with zipfile.ZipFile(wheel, 'w') as z:
        z.writestr('fixture/__init__.py', 'VALUE = 42\n')
        z.writestr('fixture-1.0.dist-info/METADATA', 'Metadata-Version: 2.1\nName: fixture\nVersion: 1.0\n')
        z.writestr('fixture-1.0.dist-info/WHEEL', 'Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n')
        z.writestr('fixture-1.0.dist-info/RECORD', '')
    wheel_sha = hashlib.sha256(wheel.read_bytes()).hexdigest()
    lock = ((f'pip=={ensurepip.version()} --hash=sha256:{"a" * 64}\n' if selected_runtime else '') +
            f'fixture==1.0 --hash=sha256:{wheel_sha}\n').encode()
    (repo / 'requirements.lock').write_bytes(lock)
    (repo / '.gpu-control').mkdir()
    manifest = {'schema_version': 1, 'task': task, 'entrypoint': 'train.py',
                'python_version': f'{sys.version_info.major}.{sys.version_info.minor}',
                'dependencies_lock': 'requirements.lock', 'gpu_profiles': ['T4'],
                'outputs': ['metrics.json'] + (['checkpoint/checkpoint.pt'] if task == 'train' else [])}
    manifest_bytes = json.dumps(manifest).encode()
    (repo / '.gpu-control' / 'experiment.json').write_bytes(manifest_bytes)
    (repo / 'train.py').write_text('import os, pathlib, fixture; '
        'p=pathlib.Path(os.environ["GPU_CONTROL_CHECKPOINT_DIR"]); ' +
        ('(p / "checkpoint.pt").write_text(str(fixture.VALUE)); ' if task == 'train' else '') +
        '(p / "metrics.json").write_text("{\\"loss\\": 0.5}")\n')
    git('add', 'train.py', 'requirements.lock', '.gpu-control')
    git('commit', '-qm', 'output')
    bundle = build_owner_source_bundle(repo, git('rev-parse', 'HEAD'))
    (dataset / 'source.zip').write_bytes(bundle['archive'])
    args = {**plan(), 'source_sha256': bundle['sha256'],
            'manifest_sha256': hashlib.sha256(manifest_bytes).hexdigest(),
            'lock_sha256': hashlib.sha256(lock).hexdigest(),
            'wheelhouse_sha256': hashlib.sha256(wheel_sha.encode()).hexdigest(), 'task': task,
            **({'kaggle_runtime_selection':{'names':['pip'],'packages':{'pip':ensurepip.version()}}}
               if selected_runtime else {})}
    stage_owner_kernel(tmp_path / 'kernel', **args)
    output = tmp_path / 'output'
    output.mkdir()
    script = (tmp_path / 'kernel' / 'runner.py').read_text()
    # Substitute the provider mount paths to test on local CPU; the embedded
    # worker and plan verification remain unchanged.
    script = script.replace('/kaggle/input', str(input_root))
    script = script.replace('/kaggle/working', str(output))
    runner = tmp_path / 'runner.py'
    runner.write_text(script)
    subprocess.run([sys.executable, '-I', str(runner)], cwd=tmp_path, check=True,
                   capture_output=True, timeout=90)
    result = json.loads((output / 'gpu-control-result.json').read_text())
    assert result['state'] == 'succeeded'
    assert (result['checkpoint']['sha256'] == hashlib.sha256(b'42').hexdigest()) if task == 'train' else result['checkpoint'] is None
    assert result['metrics']['values'] == {'loss': 0.5}
    assert result['gpu_usage_evidence'] == 'unverified'
    if task == 'train': assert (output / 'checkpoint' / 'checkpoint.pt').read_bytes() == b'42'
    verified = verify_owner_kaggle_output(output, artifact_paths=[], require_checkpoint=task == 'train')
    assert verified['state'] == 'completed_gpu_unverified'
    assert (verified['checkpoint']['sha256'] == hashlib.sha256(b'42').hexdigest()) if task == 'train' else verified['checkpoint'] is None
    if selected_runtime and layout == '{slug}' and task == 'train':
        stage_owner_kernel(tmp_path / 'bad-kernel', **{**args,
            'kaggle_runtime_selection':{'names':['pip'],'packages':{'pip':'0.0.0'}}})
        bad_output=tmp_path / 'bad-output'; bad_output.mkdir()
        bad_script=(tmp_path / 'bad-kernel' / 'runner.py').read_text().replace('/kaggle/input',str(input_root)).replace('/kaggle/working',str(bad_output))
        bad_runner=tmp_path / 'bad-runner.py'; bad_runner.write_text(bad_script)
        failed=subprocess.run([sys.executable,'-I',str(bad_runner)],cwd=tmp_path,capture_output=True,timeout=30)
        assert failed.returncode != 0
        assert verify_owner_kaggle_output(bad_output,artifact_paths=[])['failure_code']=='KAGGLE_RUNTIME_LOCK_MISMATCH'
    # A mutable dataset reference must never permit changed source to run.
    (dataset / 'source.zip').write_bytes(b'changed')
    second_output = tmp_path / 'second-output'
    second_output.mkdir()
    runner.write_text(script.replace(str(output), str(second_output)))
    failed = subprocess.run([sys.executable, '-I', str(runner)], cwd=tmp_path,
                            capture_output=True, timeout=90)
    assert failed.returncode != 0
    failure = verify_owner_kaggle_output(second_output, artifact_paths=[], require_checkpoint=task == 'train')
    assert failure['state'] == 'failed' and failure['failure_code'] == 'KAGGLE_SOURCE_DIGEST_MISMATCH'
    assert failure['output'] == '' and failure['gpu_used'] is None
    assert not (second_output / 'checkpoint' / 'checkpoint.pt').exists()


def test_generated_script_reports_expired_setup_without_running_source(tmp_path):
    stage_owner_kernel(tmp_path / 'kernel', **plan())
    input_root = tmp_path / 'input'
    (input_root / ('gc-source-' + 'a' * 32)).mkdir(parents=True)
    output = tmp_path / 'output'; output.mkdir()
    script = (tmp_path / 'kernel' / 'runner.py').read_text()
    script = script.replace('/kaggle/input', str(input_root)).replace('/kaggle/working', str(output))
    script = script.replace('deadline = time.monotonic() + config["runtime_seconds"] - min(60, config["runtime_seconds"] // 3)',
                            'deadline = time.monotonic() - 1')
    runner = tmp_path / 'runner.py'; runner.write_text(script)
    result = subprocess.run([sys.executable, '-I', str(runner)], cwd=tmp_path, capture_output=True, timeout=10)
    assert result.returncode != 0
    failure = verify_owner_kaggle_output(output, artifact_paths=[])
    assert failure['state'] == 'failed' and failure['failure_code'] == 'TRAINING_RUNTIME_LIMIT'
    assert failure['checkpoint'] is None and failure['gpu_used'] is None


def test_generated_script_reports_missing_private_dataset_without_exposing_details(tmp_path):
    stage_owner_kernel(tmp_path / 'kernel', **plan())
    input_root = tmp_path / 'input'; input_root.mkdir()
    output = tmp_path / 'output'; output.mkdir()
    script = (tmp_path / 'kernel' / 'runner.py').read_text()
    script = script.replace('/kaggle/input', str(input_root)).replace('/kaggle/working', str(output))
    runner = tmp_path / 'runner.py'; runner.write_text(script)
    result = subprocess.run([sys.executable, '-I', str(runner)], cwd=tmp_path, capture_output=True, timeout=10)
    assert result.returncode != 0
    failure = verify_owner_kaggle_output(output, artifact_paths=[])
    assert failure['failure_code'] == 'KAGGLE_INPUT_MOUNT_UNAVAILABLE'
    assert failure['output'] == '' and failure['gpu_used'] is None


def test_generated_script_runs_plan_overlay_without_modifying_repository(tmp_path):
    repo, _, git = repository_with_commit(tmp_path)
    (repo/'src'/'project').mkdir(parents=True)
    (repo/'src'/'project'/'__init__.py').write_text('VALUE = 42\n')
    (repo/'train.py').write_text('import sys,pathlib,fixture,project; assert project.VALUE==42 and sys.argv[2:]==["--steps","3"]; p=pathlib.Path(sys.argv[1]); '
        '(p/"checkpoint.pt").write_bytes(b"ok"); (p/"metrics.json").write_text(\'{"score":42}\')\n')
    git('add','train.py','src'); git('commit','-qm','training source'); commit=git('rev-parse','HEAD')
    root=tmp_path/'input'; dataset=root/('gc-source-'+'a'*32); dataset.mkdir(parents=True)
    wheel=dataset/'fixture-1.0-py3-none-any.whl'
    with zipfile.ZipFile(wheel,'w') as z:
        z.writestr('fixture/__init__.py','VALUE = 42\n')
        z.writestr('fixture-1.0.dist-info/METADATA','Metadata-Version: 2.1\nName: fixture\nVersion: 1.0\n')
        z.writestr('fixture-1.0.dist-info/WHEEL','Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n')
        z.writestr('fixture-1.0.dist-info/RECORD','')
    whash=hashlib.sha256(wheel.read_bytes()).hexdigest()
    manifest={'schema_version':1,'task':'train','entrypoint':'train.py',
        'python_version':f'{sys.version_info.major}.{sys.version_info.minor}',
        'dependencies_lock':'.gpu-control/generated-requirements.lock','gpu_profiles':['T4'],
        'outputs':['metrics.json','checkpoints'],'arguments':['{output_dir}','--steps','3'],'pythonpath':['src']}
    overlay={'manifest_json':json.dumps(manifest,separators=(',',':')),
        'lock_text':f'fixture==1.0 --hash=sha256:{whash}\n'}
    bundle=build_owner_source_bundle(repo,commit,overlay=overlay)
    (dataset/'source.zip').write_bytes(bundle['archive'])
    stage_owner_kernel(tmp_path/'kernel',**{**plan(),'source_sha256':bundle['sha256'],
        'manifest_sha256':hashlib.sha256(overlay['manifest_json'].encode()).hexdigest(),
        'lock_sha256':hashlib.sha256(overlay['lock_text'].encode()).hexdigest(),
        'wheelhouse_sha256':hashlib.sha256(whash.encode()).hexdigest()})
    output=tmp_path/'output'; output.mkdir()
    script=(tmp_path/'kernel'/'runner.py').read_text().replace('/kaggle/input',str(root)).replace('/kaggle/working',str(output))
    runner=tmp_path/'runner.py'; runner.write_text(script)
    subprocess.run([sys.executable,'-I',str(runner)],cwd=tmp_path,check=True,capture_output=True,timeout=90)
    verified=verify_owner_kaggle_output(output,artifact_paths=[])
    assert verified['state']=='completed_gpu_unverified' and verified['metrics']['values']=={'score':42}
    assert git('status','--porcelain')=='' and not (repo/'.gpu-control').exists()
