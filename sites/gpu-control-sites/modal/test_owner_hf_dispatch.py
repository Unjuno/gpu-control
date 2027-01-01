import asyncio
import hashlib
import hmac
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest
from starlette.requests import Request

import owner_hf_dispatch as lane
import provider_adapter as adapter
from canonical_json import canonical_json_bytes
from test_owner_hf_source import fixture


class Journal(dict):
    def put(self,key,value,*,skip_if_exists):
        assert skip_if_exists
        if key in self:
            return False
        self[key]=value
        return True


@pytest.mark.parametrize('fault',['valid','expired','insufficient','overage','reused','different-adapter',
                                  'different-plan','automatic-top-up','unknown-coverage','no-credit','boolean','extra'])
def test_included_credit_is_per_run_and_distinct_from_zero_gpu_charges(monkeypatch,fault):
    now=1796909000
    build='a'*40
    fp='c'*64
    monkeypatch.setenv('GPU_CONTROL_BUILD_COMMIT',build)
    plan=dict(run_id='d'*32,adapter_commit=build,control_reservation_microusd=100000,
              additional_charge_cap_microusd=0,staging_and_control_cost='included_modal_credit')
    credit=dict(run_id=plan['run_id'],plan_fingerprint=fp,adapter_commit=build,workspace='unjuno',
                no_automatic_top_up=True,source='modal_included_credit',available_after_reservations_microusd=100000,
                additional_charge_cap_microusd=0,observed_at=now-10,expires_at=now+600,
                covered_until=now+1200,evidence_sha256='b'*64)
    credit.update({'expired':{'expires_at':now+120},'insufficient':{'available_after_reservations_microusd':99999},
        'overage':{'additional_charge_cap_microusd':1},'reused':{'run_id':'2'*32},
        'different-adapter':{'adapter_commit':'a'*39+'e'},'different-plan':{'plan_fingerprint':'9'*64},
        'automatic-top-up':{'no_automatic_top_up':False},'unknown-coverage':{'covered_until':now+1199},
        'boolean':{'additional_charge_cap_microusd':False},'extra':{'debug':'unexpected'}}.get(fault,{}))
    record=dict(staging_and_control_cap_microusd=100000,included_control=credit)
    if fault=='no-credit':
        record.pop('included_control')
    assert lane._valid_funding(record,plan,fp,now)==(fault=='valid')
    assert not lane._valid_funding(record,{},fp,now)
    assert not lane._valid_funding({'staging_and_control_cap_microusd':0},plan,fp,now)


@pytest.mark.parametrize('fault',['none','expired','cost','owner','revision','checkpoint','missing','isolated',
                                  'released','scratch_unknown','included'])
def test_signed_adapter_routes_only_reviewed_owner_space(tmp_path,monkeypatch,fault):
    repo,wheels,plan,binding=fixture(tmp_path)
    plan.update(repository='Unjuno/example',expected_space_revision='e'*40,control_plane_sha='c'*40,
                image_digest='hf-python-sha256:'+'d'*64,provider_resource_id='gpu-control-provider-adapter/owner_hf_evaluation',
                gpu_count=1,accelerator='ZeroGPU',max_cost_microusd=0)
    if fault=='checkpoint':
        plan['checkpoint_source']={'run_id':'0'*32}
    if fault=='included':
        plan.update(adapter_commit='2'*40,control_reservation_microusd=100000,
                    staging_and_control_cost='included_modal_credit',additional_charge_cap_microusd=0)
    saved=json.dumps({k:v for k,v in plan.items() if k!='run_id'},separators=(',',':'))
    fp=hashlib.sha256(json.dumps(['owner',saved],separators=(',',':')).encode()).hexdigest()
    request=dict(run_id=plan['run_id'],plan_fingerprint=fp,saved_plan_json=saved)
    store=Journal()
    now=int(time.time())
    record=dict(owner='owner',verified_at=now-10,expires_at=now+600,control_plane_sha=plan['control_plane_sha'],
        image_digest=plan['image_digest'],space_revision=plan['expected_space_revision'],private_space=True,
        security_reviewed=True,scratch_bounded=True,isolation_verified=True,prepaid_extension_disabled=True,
        recovery_verified=True,cleanup_supported=True,source_transport_verified=True,
        provider_cost_cap_microusd=0,staging_and_control_cap_microusd=0)
    record.update({'expired':{'expires_at':now},'cost':{'staging_and_control_cap_microusd':1},
        'owner':{'owner':'another'},'revision':{'space_revision':'f'*40},
        'isolated':{'isolation_verified':False}}.get(fault,{}))
    if fault!='missing':
        store['hf-release-v1:'+plan['expected_space_revision']]=record
    checked=[]
    if fault=='included':
        monkeypatch.setenv('GPU_CONTROL_BUILD_COMMIT',plan['adapter_commit'])
        monkeypatch.setattr(lane,'_current_receiver',lambda _:True)
        credit=dict(run_id=plan['run_id'],plan_fingerprint=fp,adapter_commit=plan['adapter_commit'],workspace='unjuno',
            source='modal_included_credit',available_after_reservations_microusd=100000,no_automatic_top_up=True,
            additional_charge_cap_microusd=0,observed_at=now-10,expires_at=now+600,covered_until=now+1200,
            evidence_sha256='e'*64)
        store['hf-release-v2:'+plan['run_id']+':'+fp]={**record,'included_control':credit,
                                                       'staging_and_control_cap_microusd':100000}
    def observe(arguments, *, observed_seconds=None):
        checked.append(arguments)
        return {'machine_state':{'owner_hf_readiness':{'quota_state':'sufficient'}}}
    monkeypatch.setattr(adapter, '_dispatch_owner_hf_readiness', observe)
    for k,v in dict(OWNER_HF_SEPARATE_SECRET_ENABLED='true',OWNER_HF_RECOVERY_ENABLED='true',
                    OWNER_HF_EXPECTED_ACCOUNT='Unjuno',MAP_TRAINING_CONTROL_PLANE_SHA=plan['control_plane_sha'],
                    HF_TOKEN='hf_fixture',OWNER_HF_TRANSPORT_KEY='a'*64).items():
        monkeypatch.setenv(k,v)
    monkeypatch.setattr(adapter,'submission_store',store)
    monkeypatch.setattr(adapter,'nonce_store',Journal())
    monkeypatch.setattr(adapter,'data_volume',SimpleNamespace(commit=lambda:None))
    monkeypatch.setattr(adapter,'_auth_key',lambda:('test-key',bytes(32)))
    monkeypatch.setattr(adapter,'_dispatch_owner_kaggle_readiness',lambda *_:pytest.fail('Kaggle fallback'))
    monkeypatch.setattr(adapter,'_call_custom_training_worker',lambda *_:pytest.fail('Modal fallback'))
    calls=[]
    def stage(root,bound,token):
        assert bound==plan and token=='x'*32
        calls.append('stage')
        target=root/'sources'/plan['run_id']
        shutil.copytree(repo,target)
        shutil.copytree(wheels,target/'wheelhouse')
        return binding
    def send(journal,owner,bound,descriptor,stream,**kwargs):
        assert owner=='owner' and journal is store and descriptor['commit']==plan['commit']
        assert bound['approved_plan']==plan and 'source_token' not in bound
        assert len(stream.read())==descriptor['input_size_bytes']
        calls.append('send')
        if fault in ('released','scratch_unknown'):
            kwargs['release_proofs'].append('e'*64)
            return {'run_id':plan['run_id'],'tensor_observation':{'commands':6},
                    'result':{'state':'completed_gpu_unverified'}}
        raise TimeoutError()
    monkeypatch.setattr(lane,'_stage',stage)
    monkeypatch.setattr(lane,'send_once',send)
    def invoke(tool,args,n):
        raw=canonical_json_bytes(dict(version=1,key_id='test-key',owner='owner',tool=tool,arguments=args,
                                      nonce=str(n)*32,issued_at=now,expires_at=now+60))
        signature=hmac.digest(bytes(32),raw,'sha256').hex().encode()
        async def receive():
            return {'type':'http.request','body':raw,'more_body':False}
        req=Request({'type':'http','method':'POST','path':'/internal/sites/v1/tools/'+tool,
                     'headers':[(b'x-gpu-control-sites-signature',signature)]},receive)
        return asyncio.run(adapter.invoke(tool,req))
    observed=invoke('experiment_capabilities',{'owner_hf_release':request},1)
    assert observed['status']==('ok' if fault in ('none','released','scratch_unknown','included') else 'blocked')
    assert not calls
    if fault=='included':
        assert checked==[{'owner_hf_readiness':{'runtime_seconds':plan['runtime_seconds'],
            'expected_space_revision':plan['expected_space_revision'],'receiver_digest':plan['image_digest']}}]
        assert observed['machine_state']['owner_hf_readiness']['quota_state']=='sufficient'
        return
    assert not checked
    if fault=='scratch_unknown':
        monkeypatch.setattr(lane,'_stage_removed',lambda root:False)
    submission=dict(request,approved_plan=plan,owner_hf_evaluation_request={},source_token='x'*32)
    first=invoke('training_submit',submission,2)
    retry=invoke('training_submit',submission,3)
    if fault=='none':
        assert first.status_code==503 and retry=={'state':'uncertain'}
        assert calls==['stage','send']
    elif fault in ('released','scratch_unknown'):
        assert first['state']=='received'
        assert first.get('release_proof')==('e'*64 if fault=='released' else None)
        assert retry=={'state':'uncertain'}
        assert calls==['stage','send']
    else:
        assert first==retry=={'state':'blocked','reason':'HF_RELEASE_UNVERIFIED'}
        assert not calls


def test_real_stage_child_does_not_claim_downloader_alarm(tmp_path):
    """Exercise __main__ in a fresh interpreter, replacing only the network fetch."""
    repo, _, plan, _ = fixture(tmp_path)
    manifest = {**plan['manifest'], 'dependencies_lock': '.gpu-control/generated-requirements.lock'}
    raw = json.dumps(manifest, separators=(',', ':'))
    lock = '# no additional wheels\n'
    plan.update(repository='Unjuno/example', manifest=manifest, dependencies_lock=manifest['dependencies_lock'],
                manifest_sha256=hashlib.sha256(raw.encode()).hexdigest(), lock_sha256=hashlib.sha256(lock.encode()).hexdigest(),
                experiment_overlay={'manifest_json': raw, 'lock_text': lock})
    child = """
import runpy, shutil, sys
sys.path.insert(0, sys.argv[1])
import custom_training_fetch
def fetch(repository, commit, destination):
    shutil.copytree(sys.argv[2], destination)
custom_training_fetch.fetch_public_commit = fetch
runpy.run_module('owner_hf_stage', run_name='__main__')
"""
    scratch = tmp_path / 'child'
    scratch.mkdir()
    result = subprocess.run([sys.executable, '-I', '-c', child, str(Path(lane.__file__).parent), str(repo)],
                            input=json.dumps({'plan': plan}).encode(), cwd=scratch, capture_output=True, timeout=15)
    assert result.returncode == 0, result.stderr
    binding = json.loads(result.stdout)
    assert binding['commit'] == plan['commit'] and binding['lock_sha256'] == plan['lock_sha256']
    assert binding['wheelhouse_bytes'] == binding['wheelhouse_packages'] == 0


@pytest.mark.parametrize('case', ['stage-failed', 'send-failed', 'expired', 'recent', 'granted', 'racing',
                                  'wrong-plan', 'wrong-owner', 'missing-stage', 'lost-cleanup'])
def test_unsent_evidence_only_for_sealed_transfer_slot(tmp_path, monkeypatch, case):
    _, _, plan, _ = fixture(tmp_path)
    run = plan.pop('run_id')
    plan.update(repository='Unjuno/example', expected_space_revision='e'*40, control_plane_sha='c'*40,
                image_digest='hf-python-sha256:'+'d'*64, provider_resource_id='gpu-control-provider-adapter/owner_hf_evaluation',
                gpu_count=1, accelerator='ZeroGPU', max_cost_microusd=0, control_reservation_microusd=100000,
                adapter_commit='8'*40)
    saved = json.dumps(plan, separators=(',', ':'))
    fp = hashlib.sha256(json.dumps(['owner', saved], separators=(',', ':')).encode()).hexdigest()
    req = dict(run_id=run, plan_fingerprint=fp, saved_plan_json=saved, approved_plan={**plan, 'run_id':run})
    empty = {'state':'unknown', 'reason':'HF_RESULT_NOT_OBSERVED'}
    store = Journal()
    key = 'hf-send-v1:' + run
    def read():
        return lane.recover_unsent(store, 'owner', {**req, 'owner_hf_result_request':{}}, empty)
    def fail(*args, **kwargs):
        raise ValueError('must not be exposed')
    if case in ('stage-failed','send-failed','lost-cleanup'):
        monkeypatch.setattr(lane, 'release', lambda *_: True)
        monkeypatch.setattr(lane, '_stage', fail)
        if case=='send-failed':
            import io
            monkeypatch.setattr(lane, '_stage', lambda *_: {})
            monkeypatch.setattr(lane, 'assemble_owner_hf_inputs', lambda **_: (io.BytesIO(), {}))
            monkeypatch.setattr(lane, 'send_once', fail)
            monkeypatch.setenv('OWNER_HF_TRANSPORT_KEY', '0'*64)
            monkeypatch.setenv('HF_TOKEN', 'hf_test')
        if case=='lost-cleanup':
            monkeypatch.setattr(lane, '_stage_removed', lambda _: False)
        def submit():
            return lane.dispatch(store, 'owner', {**req, 'owner_hf_evaluation_request':{}})
        if case=='stage-failed':
            assert submit()==read()==dict(state='not_sent', run_id=run, plan_fingerprint=fp,
                                          reason='HF_SOURCE_PREPARATION_FAILED')
            assert submit()=={'state':'uncertain'}
        else:
            with pytest.raises(ValueError):
                submit()
            assert read()==empty and key not in store
        return
    now = int(time.time())
    end = now - (60 if case=='recent' else 400)
    if case!='missing-stage':
        store['hf-stage-v1:'+run] = fp
    store['hf-release-v2:'+run+':'+fp] = dict(owner='other' if case=='wrong-owner' else 'owner',
        space_revision=plan['expected_space_revision'], control_plane_sha=plan['control_plane_sha'],
        image_digest=plan['image_digest'], expires_at=end,
        included_control=dict(run_id=run, plan_fingerprint='f'*64 if case=='wrong-plan' else fp,
                              adapter_commit=plan['adapter_commit'], expires_at=end))
    if case=='granted':
        store[key] = fp
    if case=='racing':
        def racing_put(key, value, *, skip_if_exists):
            store[key] = fp
            return False
        monkeypatch.setattr(store, 'put', racing_put)
    if case=='expired':
        assert read()==read()==dict(state='not_sent', run_id=run, plan_fingerprint=fp,
                                    reason='HF_EXPIRED_BEFORE_SEND')
        assert store.put(key, fp, skip_if_exists=True) is False
    else:
        assert read()==empty
        assert store.get(key)==(fp if case in ('granted','racing') else None)


@pytest.mark.parametrize("lock",[b"# no additional wheels",b"# no additional wheels\n"])
def test_no_wheels_evaluation_binds_exact_lock_and_empty_bundle(tmp_path, lock):
    from custom_training_stage import stage_to_mounts
    from owner_hf_stage import prepare
    from owner_hf_input import verified_owner_hf_input
    from owner_hf_source import assemble_owner_hf_inputs
    repo, _, plan, _ = fixture(tmp_path)
    plan['repository']='Unjuno/example'
    manifest={**plan['manifest'],'dependencies_lock':'.gpu-control/generated-requirements.lock'}
    raw=json.dumps(manifest,separators=(',',':'))
    plan.update(manifest=manifest,dependencies_lock=manifest['dependencies_lock'],
                manifest_sha256=hashlib.sha256(raw.encode()).hexdigest(),lock_sha256=hashlib.sha256(lock).hexdigest(),
                experiment_overlay={'manifest_json':raw,'lock_text':lock.decode()})
    root=tmp_path/'scratch'
    root.mkdir()
    def fetch(repository,commit,destination,*,source_token=None):
        shutil.copytree(repo,destination)
    def stage(*args,**kwargs):
        return stage_to_mounts(*args,**kwargs,fetch=fetch)
    binding=prepare(root,plan,None,stage=stage)
    assert binding['wheelhouse_packages']==binding['wheelhouse_bytes']==0
    wheels=root/'sources'/plan['run_id']/'wheelhouse'
    stream,data=assemble_owner_hf_inputs(objects=repo,wheelhouse=wheels,plan=plan,stage_binding=binding)
    with stream:
        with verified_owner_hf_input(stream,data) as verified:
            assert (verified/'source.zip').is_file()
            assert not list(verified.glob('*.whl'))
    with pytest.raises(ValueError):
        assemble_owner_hf_inputs(objects=repo,wheelhouse=wheels,plan={**plan,'lock_sha256':'b'*64},
                                 stage_binding={**binding,'lock_sha256':'b'*64})
    wheels.chmod(0o700)
    (wheels/'extra-1-py3-none-any.whl').write_bytes(b'not in lock')
    with pytest.raises(ValueError):
        assemble_owner_hf_inputs(objects=repo,wheelhouse=wheels,plan=plan,stage_binding=binding)


def test_fixed_stager_assembles_commit_and_lock(tmp_path):
    from custom_training_stage import stage_to_mounts
    from owner_hf_stage import prepare
    repo,wheels,plan,binding=fixture(tmp_path)
    plan['repository']='Unjuno/example'
    root=tmp_path/'scratch'
    root.mkdir()
    def fetch(repository,commit,destination,*,source_token):
        assert (repository,commit,source_token)==(plan['repository'],plan['commit'],'x'*32)
        shutil.copytree(repo,destination)
    def download(lock,destination,**kwargs):
        assert hashlib.sha256(lock.read_bytes()).hexdigest()==plan['lock_sha256']
        assert kwargs['max_total_bytes']==56*1024**2
        shutil.copytree(wheels,destination)
        return {key:binding['wheelhouse_'+key] for key in ('sha256','packages','bytes')}
    def stage(*args,**kwargs):
        return stage_to_mounts(*args,fetch=fetch,download=download,**kwargs)
    actual=prepare(root,plan,'x'*32,stage=stage)
    assert actual==binding
    objects=root/'sources'/plan['run_id']
    stream,descriptor=lane.assemble_owner_hf_inputs(objects=objects,wheelhouse=objects/'wheelhouse',
        plan=plan,stage_binding=actual,temporary_parent=root)
    with stream:
        assert descriptor['commit']==plan['commit']
        assert descriptor['input_size_bytes']==len(stream.read())
