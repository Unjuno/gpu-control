import hashlib
import io
import asyncio
import importlib.util
import json
from pathlib import Path
import sys
import time
import zipfile

import pytest

from owner_runpod_source import assemble_owner_runpod_inputs
from test_owner_hf_source import fixture as hf_fixture


def fixture(tmp_path):
    repo,wheels,plan,binding=hf_fixture(tmp_path)
    plan.update(provider='runpod_gpu',repository='Unjuno/model',gpu_profile='T4',max_cost_microusd=10_000)
    return repo,wheels,plan,binding


def test_stages_commit_and_locked_wheels_without_using_worktree_changes(tmp_path):
    repo,wheels,plan,binding=fixture(tmp_path)
    (repo/'train.py').write_text('uncommitted change')
    (repo/'private-local').write_text('not in commit')
    source,wheelhouse,metadata=assemble_owner_runpod_inputs(objects=repo,wheelhouse=wheels,plan=plan,stage_binding=binding)
    try:
        source_data=source.read(); wheel_data=wheelhouse.read()
        assert hashlib.sha256(source_data).hexdigest()==metadata['source']['sha256']
        assert hashlib.sha256(wheel_data).hexdigest()==metadata['wheelhouse']['sha256']
        assert metadata['wheelhouse_digest']==binding['wheelhouse_sha256']
        with zipfile.ZipFile(io.BytesIO(source_data)) as archive:
            assert archive.read('train.py')==b'print("first")\n'
            assert 'private-local' not in archive.namelist()
        with zipfile.ZipFile(io.BytesIO(wheel_data)) as archive:
            assert archive.namelist()==['example-1.0-py3-none-any.whl']
            assert archive.read(archive.namelist()[0])==b'wheel fixture'
    finally:
        source.close();wheelhouse.close()


@pytest.mark.parametrize('gpu',['T4','RTX 3090','RTX A5000','RTX A4000','A40','RTX A6000','RTX 4090'])
def test_owner_overlay_is_applied_only_to_the_private_fixed_commit_snapshot(tmp_path, gpu):
    repo,wheels,plan,binding=fixture(tmp_path)
    plan['gpu_profile']=gpu
    manifest={**plan['manifest'],'gpu_profiles':[gpu],'dependencies_lock':'.gpu-control/generated-requirements.lock'}
    manifest_json=json.dumps(manifest,separators=(',',':'))
    lock_text='example==1.0 --hash=sha256:'+'a'*64+'\n'
    plan.update(manifest=manifest,manifest_sha256=hashlib.sha256(manifest_json.encode()).hexdigest(),
      lock_sha256=hashlib.sha256(lock_text.encode()).hexdigest(),dependencies_lock=manifest['dependencies_lock'],
      experiment_overlay={'manifest_json':manifest_json,'lock_text':lock_text})
    binding.update(manifest_sha256=plan['manifest_sha256'],lock_sha256=plan['lock_sha256'],
      dependencies_lock=plan['dependencies_lock'])
    source,packaged,_=assemble_owner_runpod_inputs(objects=repo,wheelhouse=wheels,plan=plan,stage_binding=binding)
    try:
        with zipfile.ZipFile(source) as archive:
            assert archive.read('.gpu-control/experiment.json')==manifest_json.encode()
            assert archive.read('.gpu-control/generated-requirements.lock')==lock_text.encode()
        assert not (repo/'.gpu-control/generated-requirements.lock').exists()
    finally:
        source.close();packaged.close()


@pytest.mark.parametrize('change',[
    {'provider':'kaggle'}, {'commit':'0'*40}, {'manifest_sha256':'0'*64},
    {'lock_sha256':'0'*64}, {'max_cost_microusd':1_000_001}, {'gpu_profile':'A100'},
])
def test_rejects_mismatched_plan_before_returning_inputs(tmp_path,change):
    repo,wheels,plan,binding=fixture(tmp_path)
    with pytest.raises((ValueError,RuntimeError)):
        assemble_owner_runpod_inputs(objects=repo,wheelhouse=wheels,plan={**plan,**change},stage_binding=binding)


def test_rejects_modified_or_symlinked_wheels(tmp_path):
    repo,wheels,plan,binding=fixture(tmp_path)
    link=tmp_path/'linked-wheels';link.symlink_to(wheels,target_is_directory=True)
    with pytest.raises(OSError):
        assemble_owner_runpod_inputs(objects=repo,wheelhouse=link,plan=plan,stage_binding=binding)
    (wheels/'example-1.0-py3-none-any.whl').write_bytes(b'changed')
    with pytest.raises(ValueError):
        assemble_owner_runpod_inputs(objects=repo,wheelhouse=wheels,plan=plan,stage_binding=binding)


def test_staged_git_and_wheel_inputs_are_accepted_by_runpod_worker(tmp_path,monkeypatch):
    repo,wheels,plan,binding=fixture(tmp_path)
    source,packaged,metadata=assemble_owner_runpod_inputs(objects=repo,wheelhouse=wheels,plan=plan,stage_binding=binding)
    try:
        source_data,wheel_data=source.read(),packaged.read()
    finally:
        source.close();packaged.close()
    runpod=Path(__file__).parents[3]/'workloads'/'runpod-owner'
    sys.path.insert(0,str(runpod))
    spec=importlib.util.spec_from_file_location('runpod_owner_end_to_end',runpod/'serverless_handler.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    image='sha256:'+'a'*64
    monkeypatch.setenv('GPU_CONTROL_IMAGE_DIGEST',image)
    worker_plan={'schema_version':1,'run_id':plan['run_id'],'owner_binding_sha256':'b'*64,
      'repository':plan['repository'],'commit':plan['commit'],'source_sha256':metadata['source']['sha256'],
      'manifest_sha256':plan['manifest_sha256'],'dependencies_lock':plan['dependencies_lock'],
      'lock_sha256':plan['lock_sha256'],'wheelhouse_sha256':metadata['wheelhouse_digest'],
      'entrypoint':plan['manifest']['entrypoint'],'arguments':plan['manifest'].get('arguments',[]),
      'outputs':plan['manifest']['outputs'],'gpu':plan['gpu_profile'],'runtime_seconds':60,
      'max_cost_microusd':plan['max_cost_microusd'],'image_digest':image,'expires_at':int(time.time())+300}
    fingerprint=hashlib.sha256(json.dumps(worker_plan,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
    events=[]
    async def claim(*_args): events.append('claim');return True
    async def fetch(_run,_owner,kind,destination,*,deadline):
        assert deadline>time.monotonic()
        events.append(kind);destination.write(source_data if kind=='source' else wheel_data);return True
    async def execute(source_dir,output,_wheels,*_args):
        events.append('execute')
        assert (source_dir/'train.py').read_bytes()==b'print("first")\n'
        (output/'metrics.json').write_text('{"loss":1}')
        return {'state':'succeeded','exit_code':0,'gpu_used':None,'output':'','output_truncated':False}
    async def store(_run,_owner,path,stream,size,checksum):
        value=stream.read();assert len(value)==size and hashlib.sha256(value).hexdigest()==checksum
        return {'artifact_id':hashlib.sha256(path.encode()).hexdigest(),'size_bytes':size,'sha256':checksum,'durable':True}
    monkeypatch.setattr(module,'run_isolated_cancellable',execute)
    # This test exercises source staging on a CPU-only CI runner. GPU identity
    # checks have separate positive and negative tests in the worker suite.
    monkeypatch.setattr(module,'_assigned_gpu_matches',lambda _profile: True)
    worker=module.OwnerWorker(execution_claim=claim,input_transport=fetch,artifact_store=store)
    result=asyncio.run(worker.handler({'input':{'plan':worker_plan,'plan_fingerprint':fingerprint,'staged_inputs':True}}))
    assert result['state']=='completed_gpu_unverified'
    assert events==['claim','source','wheelhouse','execute']


def test_runpod_only_single_profile_standalone_lock():
    from custom_training_dependencies import standalone_evaluation
    manifest = dict(schema_version=1, task='evaluate', entrypoint='eval.py', python_version='3.12',
                    dependencies_lock='.gpu-control/generated-requirements.lock', outputs=['metrics.json'])
    for gpu in ('RTX 3090','RTX A5000','RTX A4000','A40','RTX A6000','RTX 4090'):
        assert standalone_evaluation(dict(manifest, gpu_profiles=[gpu]), 'runpod_gpu')
        assert not standalone_evaluation(dict(manifest, gpu_profiles=[gpu,'L4']), 'runpod_gpu')
        assert not standalone_evaluation(dict(manifest, gpu_profiles=[gpu], python_version='3.13'), 'kaggle')
