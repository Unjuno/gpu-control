import hashlib
import io
import json
import zipfile

import pytest

from owner_hf_source import _BoundedArchive, assemble_owner_hf_inputs
from test_owner_source_bundle import repository_with_commit


def fixture(tmp_path):
    repo, _, git = repository_with_commit(tmp_path)
    manifest = {'schema_version':1, 'task':'evaluate', 'entrypoint':'train.py', 'python_version':'3.12',
                'dependencies_lock':'requirements.lock', 'gpu_profiles':['T4'], 'outputs':['metrics.json']}
    raw_manifest = json.dumps(manifest).encode()
    raw_lock = ('example==1.0 --hash=sha256:' + 'a' * 64 + '\n').encode()
    (repo / '.gpu-control').mkdir()
    (repo / '.gpu-control' / 'experiment.json').write_bytes(raw_manifest)
    (repo / 'requirements.lock').write_bytes(raw_lock)
    git('add', '.')
    git('commit', '-qm', 'evaluation')
    commit = git('rev-parse', 'HEAD')
    wheels = tmp_path / 'wheels'
    wheels.mkdir()
    wheel = wheels / 'example-1.0-py3-none-any.whl'
    wheel.write_bytes(b'wheel fixture')
    wheel_hash = hashlib.sha256(wheel.read_bytes()).hexdigest()
    wheelhouse_hash = hashlib.sha256(wheel_hash.encode()).hexdigest()
    plan = {'run_id':'a'*32, 'provider':'huggingface_space', 'execution_kind':'owner_selected_python',
            'commit':commit, 'manifest':manifest, 'manifest_sha256':hashlib.sha256(raw_manifest).hexdigest(),
            'lock_sha256':hashlib.sha256(raw_lock).hexdigest(), 'dependencies_lock':'requirements.lock',
            'command':['python','train.py'], 'runtime_seconds':60, 'paid_fallback_allowed':False,
            'provider_max_cost_microusd':0}
    binding = {'commit':commit, 'manifest_sha256':plan['manifest_sha256'], 'lock_sha256':plan['lock_sha256'],
               'dependencies_lock':'requirements.lock', 'entrypoint':'train.py', 'wheelhouse_sha256':wheelhouse_hash,
               'wheelhouse_packages':1, 'wheelhouse_bytes':wheel.stat().st_size}
    return repo, wheels, plan, binding


def test_assembles_exact_commit_and_locked_wheels_without_git_state(tmp_path):
    repo, wheels, plan, binding = fixture(tmp_path)
    (repo / 'train.py').write_text('uncommitted change')
    (repo / 'local-secret').write_text('secret outside commit')
    stream, result = assemble_owner_hf_inputs(objects=repo, wheelhouse=wheels, plan=plan, stage_binding=binding)
    try:
        with zipfile.ZipFile(stream) as inputs:
            assert set(inputs.namelist()) == {'source.zip', 'wheels/example-1.0-py3-none-any.whl'}
            source = inputs.read('source.zip')
            assert result['source_sha256'] == hashlib.sha256(source).hexdigest()
            assert inputs.read('wheels/example-1.0-py3-none-any.whl') == b'wheel fixture'
        with zipfile.ZipFile(io.BytesIO(source)) as archive:
            assert archive.read('train.py') == b'print("first")\n'
            assert 'local-secret' not in archive.namelist()
            assert all(not name.startswith('.git/') for name in archive.namelist())
    finally:
        stream.close()


@pytest.mark.parametrize('change', [
    {'provider':'kaggle'}, {'paid_fallback_allowed':True}, {'provider_max_cost_microusd':False},
    {'runtime_seconds':61}, {'commit':'0'*40}, {'manifest_sha256':'0'*64}, {'lock_sha256':'0'*64},
])
def test_rejects_unbound_source(tmp_path, change):
    repo, wheels, plan, binding = fixture(tmp_path)
    with pytest.raises((ValueError, RuntimeError)):
        assemble_owner_hf_inputs(objects=repo, wheelhouse=wheels, plan={**plan, **change}, stage_binding=binding)


def test_rejects_modified_and_symlinked_wheelhouse(tmp_path):
    repo, wheels, plan, binding = fixture(tmp_path)
    link = tmp_path / 'wheel-link'
    link.symlink_to(wheels, target_is_directory=True)
    with pytest.raises(OSError):
        assemble_owner_hf_inputs(objects=repo, wheelhouse=link, plan=plan, stage_binding=binding)
    (wheels / 'example-1.0-py3-none-any.whl').write_bytes(b'changed')
    with pytest.raises(ValueError):
        assemble_owner_hf_inputs(objects=repo, wheelhouse=wheels, plan=plan, stage_binding=binding)


def test_archive_writer_caps_forward_and_seeked_writes():
    stream=io.BytesIO()
    bounded=_BoundedArchive(stream,4)
    bounded.write(b'abcd')
    bounded.seek(1)
    bounded.write(b'z')
    bounded.seek(4)
    with pytest.raises(ValueError,match='hf_input_scratch_limit_exceeded'):
        bounded.write(b'x')
    assert stream.getvalue()==b'azcd'
