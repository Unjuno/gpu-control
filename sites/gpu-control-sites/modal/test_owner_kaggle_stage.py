import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

import pytest

from custom_training_sandbox import create_owner_kaggle_stage_sandbox
from custom_training_stage import stage_to_mounts
from owner_kaggle_stage import stage_owner_kaggle_to_mounts
from test_custom_training_source import git, make_repo


def fixture(tmp_path):
    repo, _ = make_repo(tmp_path)
    (repo / '.gpu-control').mkdir()
    manifest = {'schema_version': 1, 'task': 'train', 'entrypoint': 'train.py', 'python_version': '3.11',
                'dependencies_lock': 'requirements.lock', 'gpu_profiles': ['T4'], 'outputs': ['metrics.json', 'checkpoints']}
    raw = json.dumps(manifest).encode()
    lock = ('example==1.0 --hash=sha256:' + 'c' * 64 + '\n').encode()
    (repo / '.gpu-control/experiment.json').write_bytes(raw)
    (repo / 'requirements.lock').write_bytes(lock)
    git(repo, 'add', '.')
    git(repo, 'commit', '-m', 'training contract')
    commit = git(repo, 'rev-parse', 'HEAD')
    plan = {'repository': 'owner/project', 'commit': commit, 'run_id': 'a' * 32,
            'manifest_sha256': hashlib.sha256(raw).hexdigest(), 'lock_sha256': hashlib.sha256(lock).hexdigest(),
            'dependencies_lock': 'requirements.lock', 'command': ['python', 'train.py'], 'runtime_seconds': 60}
    source, checkpoints = tmp_path / 'source', tmp_path / 'checkpoints'
    source.mkdir()
    checkpoints.mkdir()
    def fetch(_repo, requested, target, *, source_token):
        assert requested == commit and source_token == 'fixture-token-' + 'x' * 32
        subprocess.run(['git', 'clone', '--bare', str(repo), str(target)], check=True, capture_output=True)
    def download(_lock, destination, *, python_version):
        assert python_version == '3.11'
        destination.mkdir()
        wheel = b'locked wheel fixture'
        (destination / 'example-1.0-py3-none-any.whl').write_bytes(wheel)
        wheel_hash = hashlib.sha256(wheel).hexdigest()
        return {'packages': 1, 'bytes': len(wheel), 'sha256': hashlib.sha256(wheel_hash.encode()).hexdigest()}
    def stage(*args, **kwargs):
        return stage_to_mounts(*args, **kwargs, fetch=fetch, download=download)
    return plan, source, checkpoints, stage


def test_source_stage_assembles_private_kaggle_inputs_at_exact_commit(tmp_path):
    plan, source, checkpoints, stage = fixture(tmp_path)
    result = stage_owner_kaggle_to_mounts(plan, account='example', accelerator='NvidiaTeslaT4',
        source_token='fixture-token-' + 'x' * 32, source_root=source, checkpoint_root=checkpoints, stage=stage)
    target = source / (plan['run_id'] + '-kaggle')
    marker = json.loads((target / '.gpu-control-kaggle-stage.json').read_text())
    assert marker == result and result['commit'] == plan['commit']
    assert result['dataset_id'] == 'example/gc-source-' + plan['run_id']
    kernel = json.loads((target / 'kernel/kernel-metadata.json').read_text())
    assert kernel['is_private'] is True and kernel['enable_internet'] is False
    assert kernel['dataset_sources'] == [result['dataset_id']]
    with zipfile.ZipFile(target / 'dataset/source.zip') as bundle:
        assert bundle.read('train.py') == b'old'
        assert bundle.read('.gpu-control/experiment.json')
    assert 'fixture-token' not in json.dumps(marker)
    assert (checkpoints / plan['run_id']).is_dir()


def test_failed_assembly_cleans_only_this_new_stage(tmp_path):
    plan, source, checkpoints, stage = fixture(tmp_path)
    (source / 'other-owner-data').mkdir()
    with pytest.raises(ValueError, match='training_source_binding_mismatch'):
        stage_owner_kaggle_to_mounts({**plan, 'manifest_sha256': '0' * 64}, account='example',
            accelerator='NvidiaTeslaT4', source_token='fixture-token-' + 'x' * 32,
            source_root=source, checkpoint_root=checkpoints, stage=stage)
    assert (source / 'other-owner-data').is_dir()
    assert not (source / plan['run_id']).exists()
    assert not (checkpoints / plan['run_id']).exists()
    assert not (source / (plan['run_id'] + '-kaggle')).exists()


def test_existing_target_is_never_removed(tmp_path):
    plan, source, checkpoints, stage = fixture(tmp_path)
    target = source / (plan['run_id'] + '-kaggle')
    target.mkdir()
    (target / 'keep').write_text('existing')
    with pytest.raises(ValueError, match='training_stage_already_exists'):
        stage_owner_kaggle_to_mounts(plan, account='example', accelerator='NvidiaTeslaT4',
            source_root=source, checkpoint_root=checkpoints, stage=stage)
    assert (target / 'keep').read_text() == 'existing'
    assert not (source / plan['run_id']).exists()


def test_target_created_by_another_writer_after_preflight_is_not_removed(tmp_path):
    plan, source, checkpoints, stage = fixture(tmp_path)
    target = source / (plan['run_id'] + '-kaggle')
    def racing_assemble(path, **_kwargs):
        path.mkdir()
        (path / 'keep').write_text('other writer')
        raise FileExistsError('target collision')
    with pytest.raises(FileExistsError):
        stage_owner_kaggle_to_mounts(plan, account='example', accelerator='NvidiaTeslaT4',
            source_token='fixture-token-' + 'x' * 32, source_root=source, checkpoint_root=checkpoints,
            stage=stage, assemble=racing_assemble)
    assert (target / 'keep').read_text() == 'other writer'
    assert not (source / plan['run_id']).exists()
    assert not (checkpoints / plan['run_id']).exists()


def test_checkpoint_created_by_another_writer_is_never_deleted(tmp_path):
    plan, source, checkpoints, _ = fixture(tmp_path)
    collision = checkpoints / plan['run_id']
    # The directory appears after the initial check while source fetch runs.
    def racing_stage(*args, **kwargs):
        def fetch(_repo, _commit, target, *, source_token):
            collision.mkdir()
            (collision / 'keep').write_text('other writer')
            subprocess.run(['git', 'clone', '--bare', str(tmp_path / 'repo'), str(target)], check=True, capture_output=True)
        def download(_lock, destination, *, python_version):
            destination.mkdir()
            wheel = b'locked wheel fixture'
            (destination / 'example-1.0-py3-none-any.whl').write_bytes(wheel)
            return {'packages': 1, 'bytes': len(wheel),
                    'sha256': hashlib.sha256(hashlib.sha256(wheel).hexdigest().encode()).hexdigest()}
        return stage_to_mounts(*args, **kwargs, fetch=fetch, download=download)
    with pytest.raises(FileExistsError):
        stage_owner_kaggle_to_mounts(plan, account='example', accelerator='NvidiaTeslaT4',
            source_token='fixture-token-' + 'x' * 32, source_root=source, checkpoint_root=checkpoints, stage=racing_stage)
    assert (collision / 'keep').read_text() == 'other writer'
    assert not (source / plan['run_id']).exists()


def test_created_directory_with_unreadable_identity_is_reported_unknown(tmp_path, monkeypatch):
    plan, source, checkpoints, stage = fixture(tmp_path)
    target = source / plan['run_id']
    original = Path.lstat
    def fail_identity(path, *args, **kwargs):
        if path == target and path.exists():
            raise OSError('simulated identity failure')
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, 'lstat', fail_identity)
    with pytest.raises(ValueError, match='stage_cleanup_unconfirmed'):
        stage_owner_kaggle_to_mounts(plan, account='example', accelerator='NvidiaTeslaT4',
            source_token='fixture-token-' + 'x' * 32, source_root=source, checkpoint_root=checkpoints, stage=stage)
    assert target.exists(), 'unknown ownership must not trigger deletion'


def test_stage_sandbox_is_bounded_and_receives_no_provider_credentials(tmp_path):
    plan, _, _, _ = fixture(tmp_path)
    args, options = create_owner_kaggle_stage_sandbox(plan, account='example', accelerator='NvidiaTeslaT4',
        app=object(), image=object(), source_volume=object(), checkpoint_volume=object(),
        source_token='fixture-token-' + 'x' * 32, create=lambda *args, **kwargs: (args, kwargs))
    assert args == ('python', '/root/site-modal/owner_kaggle_stage_entrypoint.py')
    assert options['runtime'] == 'gvisor' and 'gpu' not in options
    assert options['timeout'] == 600 and options['cpu'] == (1, 1) and options['memory'] == (1024, 1024)
    assert options['outbound_domain_allowlist'] == ['github.com', 'pypi.org', 'files.pythonhosted.org']
    assert options['env']['GPU_CONTROL_SOURCE_TOKEN'] == 'fixture-token-' + 'x' * 32
    assert all(not any(name in key for name in ('KAGGLE_API_TOKEN', 'RUNPOD', 'HF_TOKEN', 'HMAC'))
               for key in options['env'])
    with pytest.raises(ValueError):
        create_owner_kaggle_stage_sandbox({**plan, 'command': ['bash', '-c', 'bad']}, account='example',
            accelerator='NvidiaTeslaT4', app=None, image=None, source_volume=None, checkpoint_volume=None,
            create=lambda *a, **k: pytest.fail('must not create'))
