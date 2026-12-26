"""Owner-selected, package-free evaluation. No provider, key, GPU or package download."""
import hashlib
import json
import subprocess
import sys
import zipfile

import pytest

from custom_training_backend import CustomTrainingBackend
from custom_training_dependencies import NO_WHEELS, stage_without_wheels, standalone_plan
from custom_training_job import install_locked_dependencies
from custom_training_stage import stage_to_mounts
from owner_kaggle_input import run_mounted_owner_source
from owner_kaggle_stage import stage_owner_kaggle_to_mounts
from owner_runpod_source import assemble_owner_runpod_inputs
from owner_runpod_source_stage import stage
from test_owner_source_bundle import repository_with_commit


def digest(data):
    return hashlib.sha256(data).hexdigest()


def example(tmp_path, provider):
    repo, _, git = repository_with_commit(tmp_path)
    (repo / 'metrics.py').write_text(
        "from pathlib import Path\nimport importlib.util, json, os\n"
        "assert importlib.util.find_spec('pip') is None\n"
        "p=Path(os.environ['GPU_CONTROL_CHECKPOINT_DIR']) / 'metrics.json'\n"
        "p.write_text(json.dumps({'score': sum(range(10))}))\n")
    git('add', 'metrics.py')
    git('commit', '-qm', 'evaluate')
    sha = git('rev-parse', 'HEAD')
    manifest = {'schema_version':1, 'task':'evaluate', 'entrypoint':'metrics.py',
                'python_version':'3.13' if provider=='kaggle' else '3.12',
                'dependencies_lock':'.gpu-control/generated-requirements.lock',
                'gpu_profiles':['T4'] if provider=='kaggle' else ['T4','L4'],
                'outputs':['metrics.json']}
    raw = json.dumps(manifest, separators=(',', ':'))
    plan = {'provider':provider, 'execution_kind':'owner_selected_python',
            'repository':'owner/example', 'commit':sha, 'run_id':'a'*32, 'manifest':manifest,
            'dependencies_lock':manifest['dependencies_lock'], 'command':['python','metrics.py'],
            'manifest_sha256':digest(raw.encode()), 'lock_sha256':digest(NO_WHEELS),
            'experiment_overlay':{'manifest_json':raw, 'lock_text':NO_WHEELS.decode()},
            'runtime_seconds':180, 'max_cost_microusd':500000, 'gpu_profile':'T4'}
    sources, checkpoints = tmp_path/'sources', tmp_path/'checkpoints'
    sources.mkdir()
    checkpoints.mkdir()

    def fetch(repository, commit, target):
        assert repository == plan['repository'] and commit == sha
        subprocess.run(['git','clone','--bare',str(repo),str(target)], check=True, capture_output=True)

    def prepare(*args, **kwargs):
        assert kwargs['download'] is stage_without_wheels
        return stage_to_mounts(*args, **{'source_root':sources,'checkpoint_root':checkpoints,
                                         'fetch':fetch,**kwargs})
    return plan, sources, checkpoints, prepare


def test_kaggle_private_pipeline_generates_a_pinned_runner_without_package_install(tmp_path):
    plan, sources, checkpoints, prepare = example(tmp_path, 'kaggle')
    response = stage_owner_kaggle_to_mounts(plan,account='example',accelerator='NvidiaTeslaT4',
        source_root=sources,checkpoint_root=checkpoints,stage=prepare)
    assert response['wheelhouse_sha256'] == digest(b'')
    target = sources / (plan['run_id']+'-kaggle')
    metadata = json.loads((target/'kernel/kernel-metadata.json').read_text())
    assert metadata['is_private'] and not metadata['enable_internet'] and metadata['enable_gpu']
    assert not list((target/'dataset').glob('*.whl'))
    with zipfile.ZipFile(target/'dataset/source.zip') as bundle:
        assert bundle.read(plan['dependencies_lock']) == NO_WHEELS
        assert bundle.read('.gpu-control/experiment.json') == plan['experiment_overlay']['manifest_json'].encode()
    output = tmp_path/'output'
    output.mkdir()

    def evaluate():
        return run_mounted_owner_source(target/'dataset',response['source_sha256'],'metrics.py',
            manifest_sha256=plan['manifest_sha256'],lock_sha256=plan['lock_sha256'],
            wheelhouse_sha256=response['wheelhouse_sha256'],work_root=tmp_path,
            checkpoint_dir=output,runtime_seconds=30,allow_evaluation_without_checkpoint=True)

    if sys.version_info[:2] == (3,13):
        result = evaluate()
        assert result['state']=='succeeded' and result['metrics']['values']=={'score':45}
        assert result['checkpoint'] is None
    else:
        with pytest.raises(ValueError,match='kaggle_python_version_mismatch'):
            evaluate()


def test_runpod_control_stage_binds_a_canonical_empty_zip_and_rejects_replacements(tmp_path):
    plan, sources, _, prepare = example(tmp_path, 'runpod_gpu')
    saved = json.dumps({k:v for k,v in plan.items() if k!='run_id'},separators=(',',':'))
    request = {'owner':'owner','saved_plan_json':saved,'plan':plan,
               'plan_fingerprint':digest(json.dumps(['owner',saved],separators=(',',':')).encode())}
    binding = stage(request,stage_fn=prepare)['binding']
    root = sources/plan['run_id']
    assert binding['wheelhouse_packages']==binding['wheelhouse_bytes']==0
    assert binding['wheelhouse_sha256']==digest(b'')
    for change in ({'wheelhouse_packages':1},{'wheelhouse_bytes':1},{'wheelhouse_sha256':'a'*64},
                   {'wheelhouse_bytes':1,'wheelhouse_packages':1}):
        assert not CustomTrainingBackend.valid_runpod_stage_binding({**binding,**change},plan)
    with pytest.raises(ValueError):
        stage({**request,'owner':'other'},stage_fn=prepare)
    def assemble():
        return assemble_owner_runpod_inputs(objects=root,wheelhouse=root/'wheelhouse',plan=plan,stage_binding=binding)
    source, archive, metadata = assemble()
    with source, archive:
        data = archive.read()
        assert data == b'PK\x05\x06'+bytes(18)
        assert metadata['wheelhouse']=={'size_bytes':len(data),'sha256':digest(data)}
        with zipfile.ZipFile(source) as bundle:
            assert bundle.read(plan['dependencies_lock'])==NO_WHEELS
    other = tmp_path/'extra-wheelhouse'
    other.mkdir()
    (other/'other.whl').write_bytes(b'extra')
    with pytest.raises(ValueError,match='invalid_wheelhouse'):
        assemble_owner_runpod_inputs(objects=root,wheelhouse=other,plan=plan,stage_binding=binding)


@pytest.mark.parametrize('provider',['runpod_gpu','kaggle'])
def test_standalone_does_not_relax_training_or_undeclared_packages(tmp_path,provider):
    plan, *_ = example(tmp_path,provider)
    assert standalone_plan(plan,provider)
    for change in ({'task':'train'},{'arguments':['--other']},{'outputs':['checkpoint','metrics.json']},
                   {'kaggle_runtime_packages':{'torch':'2.0'}}):
        assert not standalone_plan({**plan,'manifest':{**plan['manifest'],**change}},provider)
    assert not standalone_plan({**plan,'experiment_overlay':None},provider)
    assert not standalone_plan({**plan,'lock_sha256':'0'*64},provider)
    assert not standalone_plan({**plan,'kaggle_runtime_package_names':['torch']},provider)
    lock, wheels = tmp_path/'fixture.lock', tmp_path/'empty'
    wheels.mkdir()
    for raw in [b'',b'# comment',NO_WHEELS+b'other\n',b'\xef\xbb\xbf'+NO_WHEELS]:
        lock.write_bytes(raw)
        with pytest.raises(ValueError,match='training_lock_mismatch'):
            stage_without_wheels(lock,tmp_path/'download',python_version='3.12')
        with pytest.raises(ValueError,match='invalid_wheelhouse'):
            install_locked_dependencies(tmp_path,lock.name,wheels,tmp_path/'venv',standalone=True)
    lock.write_bytes(NO_WHEELS)
    with pytest.raises(ValueError,match='invalid_wheelhouse'):
        install_locked_dependencies(tmp_path,lock.name,wheels,tmp_path/'venv')
    (wheels/'unexpected.whl').write_bytes(b'extra')
    with pytest.raises(ValueError,match='invalid_wheelhouse'):
        install_locked_dependencies(tmp_path,lock.name,wheels,tmp_path/'venv',standalone=True)
