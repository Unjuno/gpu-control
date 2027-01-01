import hashlib
import io
import json
import sys
import zipfile

import pytest

import owner_hf_evaluation as evaluation
from owner_hf_source import assemble_owner_hf_inputs
from owner_source_runner import run_owner_source
from owner_hf_output_verify import encode_owner_hf_report, verify_owner_hf_output
from owner_hf_plan_binding import validate_owner_hf_plan_binding
from test_owner_hf_source import fixture


def test_verified_hf_evaluation_delivers_bound_checkpoint_to_isolated_runner(tmp_path, monkeypatch):
    repo, wheels, plan, binding = fixture(tmp_path)
    (repo / 'train.py').write_text('import os, pathlib; '
        'assert pathlib.Path(os.environ["GPU_CONTROL_INPUT_CHECKPOINT"]).read_bytes() == b"weights"; '
        'pathlib.Path(os.environ["GPU_CONTROL_CHECKPOINT_DIR"], "metrics.json").write_text("ok")\n')
    import subprocess
    subprocess.run(['git','-C',str(repo),'add','train.py'],check=True)
    subprocess.run(['git','-C',str(repo),'commit','-qm','bound evaluation'],check=True)
    commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()
    plan={**plan,'commit':commit}
    binding={**binding,'commit':commit}
    checkpoint=b'weights'
    checkpoint_descriptor={'size_bytes':len(checkpoint),'sha256':hashlib.sha256(checkpoint).hexdigest()}
    plan['checkpoint_source']={'run_id':'b'*32,'provider':'kaggle','plan_fingerprint':'c'*64,
                               'source_commit':'d'*40,**checkpoint_descriptor}
    stream,descriptor=assemble_owner_hf_inputs(objects=repo,wheelhouse=wheels,plan=plan,stage_binding=binding,
        checkpoint_stream=io.BytesIO(checkpoint),checkpoint_descriptor=checkpoint_descriptor)
    output=tmp_path / 'outputs'
    def isolated_fixture(stage, source_sha, entrypoint, **kwargs):
        # This is a local fixture, not evidence of provider isolation or GPU.
        assert (stage / 'source.zip').is_file()
        assert not (stage / 'checkpoint.pt').exists()
        return run_owner_source((stage / 'source.zip').read_bytes(),source_sha,entrypoint,sys.executable,
            work_root=kwargs['work_root'],checkpoint_dir=kwargs['checkpoint_dir'],runtime_seconds=5,
            input_checkpoint=kwargs['input_checkpoint'])
    monkeypatch.setattr(evaluation,'run_mounted_owner_source',isolated_fixture)
    try:
        result=evaluation.run_verified_owner_hf_evaluation(stream,descriptor,plan,work_root=tmp_path,output_dir=output)
        assert result['state']=='succeeded'
        assert (output / 'metrics.json').read_text()=='ok'
        with pytest.raises(ValueError, match='invalid_hf_checkpoint_binding'):
            evaluation.run_verified_owner_hf_evaluation(stream,descriptor,
                {**plan,'checkpoint_source':{**plan['checkpoint_source'],'sha256':'0'*64}},work_root=tmp_path,output_dir=output)
        with pytest.raises(ValueError, match='invalid_hf_work_root'):
            evaluation.run_verified_owner_hf_evaluation(stream,descriptor,plan,work_root=tmp_path,output_dir=output)
        with pytest.raises(ValueError, match='invalid_hf_work_root'):
            evaluation.run_verified_owner_hf_evaluation(stream,descriptor,plan,work_root=tmp_path,output_dir=tmp_path)
        assert not list(tmp_path.glob('gpu-control-hf-input-*'))
        assert not list(tmp_path.glob('gpu-control-hf-stage-*'))
    finally:
        stream.close()


def test_checkpoint_free_evaluation_never_exposes_an_input_checkpoint(tmp_path, monkeypatch):
    repo,wheels,plan,binding=fixture(tmp_path)
    stream,descriptor=assemble_owner_hf_inputs(objects=repo,wheelhouse=wheels,plan=plan,stage_binding=binding)
    output=tmp_path / 'outputs'
    def isolated_fixture(stage,source_sha,entrypoint,**kwargs):
        assert 'input_checkpoint' not in kwargs
        assert (stage / 'source.zip').is_file()
        return {'state':'succeeded'}
    monkeypatch.setattr(evaluation,'run_mounted_owner_source',isolated_fixture)
    try:
        assert evaluation.run_verified_owner_hf_evaluation(stream,descriptor,plan,work_root=tmp_path,output_dir=output)['state']=='succeeded'
        with pytest.raises(ValueError,match='invalid_hf_evaluation_plan'):
            evaluation.run_verified_owner_hf_evaluation(stream,descriptor,{**plan,'paid_fallback_allowed':True},work_root=tmp_path,output_dir=output)
    finally:
        stream.close()


def test_invalid_input_does_not_create_or_consume_output_directory(tmp_path):
    repo,wheels,plan,binding=fixture(tmp_path)
    stream,descriptor=assemble_owner_hf_inputs(objects=repo,wheelhouse=wheels,plan=plan,stage_binding=binding)
    output=tmp_path / 'outputs'
    try:
        with pytest.raises(ValueError,match='hf_source_digest_mismatch'):
            evaluation.run_verified_owner_hf_evaluation(stream,{**descriptor,'source_sha256':'0'*64},plan,
                work_root=tmp_path,output_dir=output)
        assert not output.exists()
    finally:
        stream.close()


def test_input_verification_timeout_does_not_start_or_consume_output(tmp_path,monkeypatch):
    import owner_hf_input
    repo,wheels,plan,binding=fixture(tmp_path)
    stream,descriptor=assemble_owner_hf_inputs(objects=repo,wheelhouse=wheels,plan=plan,stage_binding=binding)
    output=tmp_path / 'outputs'
    calls=0
    def expired_after_start(_deadline):
        nonlocal calls
        calls += 1
        if calls >= 3:
            raise TimeoutError('owner_source_runtime_expired')
    monkeypatch.setattr(owner_hf_input,'check_deadline',expired_after_start)
    monkeypatch.setattr(evaluation,'run_mounted_owner_source',lambda *a,**k: pytest.fail('must not start after timeout'))
    try:
        with pytest.raises(TimeoutError,match='owner_source_runtime_expired'):
            evaluation.run_verified_owner_hf_evaluation(stream,descriptor,plan,work_root=tmp_path,output_dir=output)
        assert not output.exists()
        assert not list(tmp_path.glob('gpu-control-hf-input-*'))
    finally:
        stream.close()


def test_input_time_is_subtracted_from_the_workload_deadline(tmp_path,monkeypatch):
    import owner_hf_input
    from types import SimpleNamespace
    repo,wheels,plan,binding=fixture(tmp_path)
    stream,descriptor=assemble_owner_hf_inputs(objects=repo,wheelhouse=wheels,plan=plan,stage_binding=binding)
    ticks=iter([100.0,107.0])
    monkeypatch.setattr(evaluation,'time',SimpleNamespace(monotonic=lambda:next(ticks)))
    monkeypatch.setattr(evaluation,'check_deadline',lambda _:None)
    monkeypatch.setattr(owner_hf_input,'check_deadline',lambda _:None)
    def runner(*args,**kwargs):
        assert kwargs['runtime_seconds']==53
        return {'state':'succeeded'}
    monkeypatch.setattr(evaluation,'run_mounted_owner_source',runner)
    try:
        assert evaluation.run_verified_owner_hf_evaluation(stream,descriptor,plan,
            work_root=tmp_path,output_dir=tmp_path / 'outputs')['state']=='succeeded'
    finally:
        stream.close()


@pytest.mark.parametrize('expired_check',[1,2])
def test_expiry_before_dispatch_never_consumes_output(tmp_path,monkeypatch,expired_check):
    import owner_hf_input
    repo,wheels,plan,binding=fixture(tmp_path)
    stream,descriptor=assemble_owner_hf_inputs(objects=repo,wheelhouse=wheels,plan=plan,stage_binding=binding)
    output=tmp_path / 'outputs'
    calls=0
    def expire(_deadline):
        nonlocal calls
        calls+=1
        if calls==expired_check:
            raise TimeoutError('owner_source_runtime_expired')
    monkeypatch.setattr(owner_hf_input,'check_deadline',lambda _:None)
    monkeypatch.setattr(evaluation,'check_deadline',expire)
    monkeypatch.setattr(evaluation,'run_mounted_owner_source',lambda *a,**k:pytest.fail('must not dispatch'))
    try:
        with pytest.raises(TimeoutError,match='owner_source_runtime_expired'):
            evaluation.run_verified_owner_hf_evaluation(stream,descriptor,plan,work_root=tmp_path,output_dir=output)
        assert not output.exists()
        assert not list(tmp_path.glob('gpu-control-hf-input-*'))
        assert not list(tmp_path.glob('gpu-control-hf-stage-*'))
    finally:
        stream.close()


def test_ambiguous_runner_failure_preserves_output(tmp_path,monkeypatch):
    repo,wheels,plan,binding=fixture(tmp_path)
    stream,descriptor=assemble_owner_hf_inputs(objects=repo,wheelhouse=wheels,plan=plan,stage_binding=binding)
    output=tmp_path / 'outputs'
    def runner(*args,**kwargs):
        (kwargs['checkpoint_dir'] / 'partial.pt').write_bytes(b'partial')
        raise RuntimeError('lost worker response')
    monkeypatch.setattr(evaluation,'run_mounted_owner_source',runner)
    try:
        with pytest.raises(RuntimeError,match='lost worker response'):
            evaluation.run_verified_owner_hf_evaluation(stream,descriptor,plan,work_root=tmp_path,output_dir=output)
        assert (output / 'partial.pt').read_bytes()==b'partial'
    finally:
        stream.close()


def test_receipt_requires_valid_identity_before_running(tmp_path,monkeypatch):
    monkeypatch.setattr(evaluation,'run_verified_owner_hf_evaluation',lambda *a,**k:pytest.fail('must not dispatch'))
    with pytest.raises(ValueError,match='invalid_hf_result_identity'):
        evaluation.run_owner_hf_evaluation_with_receipt(None,{}, {},owner='other owner',plan_fingerprint='a'*64,
            saved_plan_json='{}',work_root=tmp_path,output_dir=tmp_path / 'output')
    with pytest.raises(ValueError,match='invalid_hf_result_identity'):
        evaluation.run_owner_hf_evaluation_with_receipt(None,{}, {},owner='owner',plan_fingerprint='bad',
            saved_plan_json='{}',work_root=tmp_path,output_dir=tmp_path / 'output')
    with pytest.raises(ValueError,match='invalid_hf_result_identity'):
        evaluation.run_owner_hf_evaluation_with_receipt(None,{}, {'run_id':'a'*32},owner='owner',plan_fingerprint='f'*64,
            saved_plan_json='{}',work_root=tmp_path,output_dir=tmp_path / 'output')


def test_owner_plan_binding_matches_javascript_fingerprint_and_rejects_changes():
    saved='{"label":"実験\\\"\\n","flag":true}'
    fingerprint='b723e0f7cff87275045132484f302a749b93d7945d94e365e888c97253f0b3d8'
    plan={'run_id':'a'*32,'label':'実験"\n','flag':True}
    validate_owner_hf_plan_binding('owner',fingerprint,saved,plan)
    for owner,raw,changed in [('other',saved,plan),('owner',saved+' ',plan),
                              ('owner',saved,{**plan,'flag':1}),('owner','{"flag":true,"flag":true}',plan)]:
        with pytest.raises(ValueError,match='invalid_hf_result_identity'):
            validate_owner_hf_plan_binding(owner,fingerprint,raw,changed)


def test_full_local_evaluation_installs_locked_wheel_and_reads_checkpoint(tmp_path):
    repo,wheels,plan,binding=fixture(tmp_path)
    wheel=next(wheels.iterdir())
    with zipfile.ZipFile(wheel,'w') as archive:
        archive.writestr('example/__init__.py','VALUE = 42\n')
        archive.writestr('example-1.0.dist-info/METADATA','Metadata-Version: 2.1\nName: example\nVersion: 1.0\n')
        archive.writestr('example-1.0.dist-info/WHEEL','Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n')
        archive.writestr('example-1.0.dist-info/RECORD','')
    wheel_sha=hashlib.sha256(wheel.read_bytes()).hexdigest()
    lock=f'example==1.0 --hash=sha256:{wheel_sha}\n'.encode()
    (repo / 'requirements.lock').write_bytes(lock)
    (repo / 'train.py').write_text('import os, pathlib, example; '
        'assert pathlib.Path(os.environ["GPU_CONTROL_INPUT_CHECKPOINT"]).read_bytes() == b"weights"; '
        'pathlib.Path(os.environ["GPU_CONTROL_CHECKPOINT_DIR"], "metrics.json").write_text("{\\"score\\": 42}")\n')
    import subprocess
    subprocess.run(['git','-C',str(repo),'add','.'],check=True)
    subprocess.run(['git','-C',str(repo),'commit','-qm','complete evaluation'],check=True)
    commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()
    plan={**plan,'commit':commit,'lock_sha256':hashlib.sha256(lock).hexdigest()}
    binding={**binding,'commit':commit,'lock_sha256':plan['lock_sha256'],
        'wheelhouse_sha256':hashlib.sha256(wheel_sha.encode()).hexdigest(),'wheelhouse_bytes':wheel.stat().st_size}
    checkpoint=b'weights'
    checkpoint_descriptor={'size_bytes':len(checkpoint),'sha256':hashlib.sha256(checkpoint).hexdigest()}
    plan['checkpoint_source']={'run_id':'b'*32,'provider':'kaggle','plan_fingerprint':'c'*64,
                               'source_commit':'d'*40,**checkpoint_descriptor}
    stream,descriptor=assemble_owner_hf_inputs(objects=repo,wheelhouse=wheels,plan=plan,stage_binding=binding,
        checkpoint_stream=io.BytesIO(checkpoint),checkpoint_descriptor=checkpoint_descriptor)
    output=tmp_path / 'outputs'
    try:
        saved_plan_json=json.dumps({key:value for key,value in plan.items() if key!='run_id'},
            ensure_ascii=False,separators=(',',':'))
        fingerprint=hashlib.sha256(json.dumps(['owner',saved_plan_json],ensure_ascii=False,
            separators=(',',':')).encode()).hexdigest()
        receipt=evaluation.run_owner_hf_evaluation_with_receipt(stream,descriptor,plan,owner='owner',
            plan_fingerprint=fingerprint,saved_plan_json=saved_plan_json,work_root=tmp_path,output_dir=output)
        assert receipt['owner']=='owner' and receipt['run_id']==plan['run_id']
        assert receipt['plan_fingerprint']==fingerprint and receipt['source_commit']==commit
        assert len(receipt['report_sha256'])==64
        verified=receipt['result']
        assert verified['state']=='completed_gpu_unverified'
        assert verified['gpu_used'] is None and verified['cleanup']=='unknown'
        assert verified['metrics']['values']=={'score':42}
        result={'state':'succeeded','exit_code':0,'output':verified['output'],
            'output_truncated':verified['output_truncated'],'gpu_activity_seen':False,
            'checkpoint':verified['checkpoint'],'metrics':verified['metrics'],'artifacts':verified['artifacts']}
        report=encode_owner_hf_report(result)
        assert hashlib.sha256(report).hexdigest()==receipt['report_sha256']
        from owner_hf_output_verify import record_owner_hf_output
        from owner_hf_plan_binding import read_owner_hf_receipt, save_verified_hf_receipt
        class Journal(dict):
            def put(self, key, data, *, skip_if_exists):
                assert skip_if_exists
                if key in self:
                    return False
                self[key] = data
                return True
        store = Journal()
        args = dict(run_id=plan['run_id'], approved_plan=plan, saved_plan_json=saved_plan_json,
                    plan_fingerprint=fingerprint, owner_hf_result_request={})
        assert read_owner_hf_receipt(store, 'owner', args)['state'] == 'unknown'
        for _ in range(2):
            assert record_owner_hf_output(store, 'owner', args, output, report) == receipt
        assert len(store) == 1
        with pytest.raises(ValueError, match='hf_receipt_conflict'):
            save_verified_hf_receipt(store, 'owner', args, {**receipt, 'report_sha256':'f'*64})
        for other, request in [('other',args), ('owner',{**args,'run_id':'0'*32}),
                               ('owner',{**args,'owner_hf_result_request':{'path':'invalid'}})]:
            with pytest.raises(ValueError):
                read_owner_hf_receipt(store, other, request)
        assert read_owner_hf_receipt(store, 'owner', args) == receipt
        with pytest.raises(ValueError,match='invalid_hf_output'):
            verify_owner_hf_output(output,report,plan={**plan,'paid_fallback_allowed':True})
        with pytest.raises(ValueError,match='invalid_output_snapshot'):
            verify_owner_hf_output(output,json.dumps({**result,'gpu_usage_evidence':'verified'}).encode(),plan=plan)
        (output / 'metrics.json').write_text('{"score":43}')
        with pytest.raises(ValueError,match='output_digest_mismatch'):
            verify_owner_hf_output(output,report,plan=plan)
    finally:
        stream.close()
