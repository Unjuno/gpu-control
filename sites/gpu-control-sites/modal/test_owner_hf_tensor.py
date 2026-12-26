import hashlib
import io
import json
from pathlib import Path
import platform
import struct
import subprocess
import sys
from types import SimpleNamespace
import zipfile

import pytest

from owner_hf_source import assemble_owner_hf_inputs
from owner_hf_output_verify import verify_owner_hf_output
from test_owner_hf_source import fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'workloads/hf-owner'))
try:
    import verified_evaluation as adapter
    import stage_transport
    import tensor_worker
finally:
    sys.path.pop(0)


def test_approved_output_slots_only(tmp_path):
    root = tmp_path/'private'
    slots = adapter._allocate_outputs(root, ['metrics.json', 'checkpoint/model.pt', 'artifacts/train/a.bin'])
    assert {str(s.relative_to(root)) for s in slots} == {'metrics.json', 'model.pt', 'artifacts/train/a.bin'}
    assert all(s.stat().st_size == 0 for s in slots)
    with pytest.raises(FileExistsError):
        adapter._allocate_outputs(root, ['metrics.json'])
    for outputs in [['checkpoint/metrics.json'], ['artifacts/x', 'artifacts/x/y'], ['artifacts/../x'],
                    ['checkpoint'], ['artifacts/'+'a/'*70+'x']]:
        with pytest.raises(ValueError):
            adapter._allocate_outputs(tmp_path/'invalid', ['metrics.json', *outputs])
        assert not (tmp_path/'invalid').exists()


def stage(tmp_path, *, bad_lock=False):
    repo, wheels, plan, binding = fixture(tmp_path)
    wheel = next(wheels.iterdir())
    with zipfile.ZipFile(wheel,'w') as archive:
        archive.writestr('example/__init__.py', 'VALUE = 23\n')
    sha = hashlib.sha256(wheel.read_bytes()).hexdigest()
    lock = ('example==1.0 --hash=sha256:' + ('b'*64 if bad_lock else sha) + '\n').encode()
    (repo/'requirements.lock').write_bytes(lock)
    (repo/'train.py').write_text("""
import os, struct, example, tensor_client as tc
from pathlib import Path
assert Path(os.environ['GPU_CONTROL_INPUT_CHECKPOINT']).read_bytes()==b'weights'
x=tc.matrix(1,2,struct.pack('<2f',2,3))
y=tc.matrix(2,1,struct.pack('<2f',4,5))
assert struct.unpack('<f',(x@y).read())[0]==example.VALUE
Path(os.environ['GPU_CONTROL_CHECKPOINT_DIR'],'metrics.json').write_text('{"score":23}')
""")
    subprocess.run(['git','-C',str(repo),'commit','-qam','tensor evaluation'],check=True)
    commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()
    (repo/'train.py').write_text('raise RuntimeError("uncommitted")')
    lock_sha = hashlib.sha256(lock).hexdigest()
    checkpoint = {'size_bytes':7,'sha256':hashlib.sha256(b'weights').hexdigest()}
    plan.update(commit=commit,lock_sha256=lock_sha,expected_space_revision='a'*40,
                accelerator='ZeroGPU',gpu_count=1,image_digest=adapter.runtime_identity(),max_cost_microusd=0,
                control_plane_sha='f'*40,provider_resource_id='gpu-control-provider-adapter/owner_hf_evaluation',
                checkpoint_source={'run_id':'b'*32,'provider':'kaggle',
                'plan_fingerprint':'c'*64,'source_commit':'d'*40,**checkpoint})
    binding.update(commit=commit,lock_sha256=lock_sha,wheelhouse_sha256=hashlib.sha256(sha.encode()).hexdigest(),
                   wheelhouse_bytes=wheel.stat().st_size)
    stream,descriptor=assemble_owner_hf_inputs(objects=repo,wheelhouse=wheels,plan=plan,stage_binding=binding,
        checkpoint_stream=io.BytesIO(b'weights'),checkpoint_descriptor=checkpoint)
    saved=json.dumps({k:v for k,v in plan.items() if k!='run_id'},separators=(',',':'))
    fp=hashlib.sha256(json.dumps(['owner',saved],separators=(',',':')).encode()).hexdigest()
    return dict(stream=stream,descriptor=descriptor,plan=plan,owner='owner',saved_plan_json=saved,
                plan_fingerprint=fp,space_revision='a'*40,work_root=tmp_path,output_dir=tmp_path/'out')


@pytest.mark.parametrize('defect',['owner','revision','commit','source','lock','checkpoint','entrypoint'])
def test_mismatch_never_launches(tmp_path,monkeypatch,defect):
    args=stage(tmp_path,bad_lock=defect=='lock')
    monkeypatch.setattr(adapter,'evaluate',lambda *a,**kw:pytest.fail('unexpected GPU request'))
    if defect=='owner': args['owner']='other'
    if defect=='revision': args['space_revision']='f'*40
    if defect=='commit': args['descriptor']['commit']='f'*40
    if defect=='source': args['descriptor']['source_sha256']='f'*64
    if defect=='checkpoint': args['descriptor']['checkpoint']={**args['descriptor']['checkpoint'],'size_bytes':8}
    if defect=='entrypoint': args['plan']['command'][1]='other.py'
    with args['stream'], pytest.raises(ValueError):
        adapter.evaluate_verified_input(**args)
    assert not args['output_dir'].exists()


def test_pinned_source_to_verified_metrics(tmp_path,monkeypatch):
    args=stage(tmp_path)
    def execute(source,output,entry,arguments,*,deadline):
        assert 'uncommitted' not in (source/entry).read_text()
        assert (source/'.hf-runtime'/'checkpoint.pt').read_bytes()==b'weights'
        if sys.platform=='linux' and platform.machine()=='x86_64':
            class MockBroker:
                count=0
                cuda_matmuls=0
                def apply(self,frame):
                    self.count+=1
                    if self.count==4:
                        assert frame==struct.pack('>BII',8,3,0)
                        return struct.pack('<f',23)
                    return struct.pack('>I',self.count)
                def close(self):
                    pass
            broker=MockBroker()
            broker.deadline=deadline
            return tensor_worker._launch(broker,source,output,entry,arguments)
        (output/'metrics.json').write_text('{"score":23}')
        return {'commands':0,'synchronized_cuda_matmuls':0}
    monkeypatch.setattr(adapter,'evaluate',execute)
    with args['stream']:
        report,evidence=adapter.evaluate_verified_input(**args)
    result=verify_owner_hf_output(args['output_dir'],report,plan=args['plan'])
    assert result['metrics']['values']=={'score':23}
    assert evidence['synchronized_cuda_matmuls']==0
    assert result['gpu_used'] is None and result['cleanup']=='unknown'


    from owner_hf_output_verify import record_owner_hf_output
    from owner_hf_plan_binding import read_owner_hf_receipt
    class Store(dict):
        def put(self,key,data,*,skip_if_exists):
            assert skip_if_exists
            if key in self:
                return False
            self[key]=data
            return True
    store=Store()
    request=dict(approved_plan=args['plan'],saved_plan_json=args['saved_plan_json'],
                 plan_fingerprint=args['plan_fingerprint'],owner_hf_result_request={},run_id=evidence['run_id'])
    def record(parent,raw=report):
        receipt=record_owner_hf_output(store,args['owner'],request,args['output_dir'],raw,
                                       trusted_tensor_observation=parent)
        assert read_owner_hf_receipt(store,args['owner'],request)==receipt
        return receipt
    with pytest.raises(ValueError,match='invalid_hf_tensor_observation'):
        record(evidence)
    # Synthetic trusted-parent observation tests correlation only.
    parent={**evidence,'commands':6,'synchronized_cuda_matmuls':1}
    with pytest.raises(ValueError,match='invalid_hf_tensor_observation'):
        record(parent,report+b' ')
    assert not store
    saved=record(parent)
    assert saved['result']==result and record(parent)==saved and len(store)==1
    with pytest.raises(ValueError,match='hf_receipt_conflict'):
        record({**parent,'commands':7})
    assert record(parent)==saved


def test_journal_keeps_parent_observation_separate_and_bound(tmp_path):
    from owner_hf_plan_binding import save_verified_hf_receipt, read_owner_hf_receipt
    args=stage(tmp_path)
    args['stream'].close()
    plan=args['plan']
    request=dict(approved_plan=plan,saved_plan_json=args['saved_plan_json'],plan_fingerprint=args['plan_fingerprint'],
                 owner_hf_result_request={},run_id=plan['run_id'])
    observation=dict(commands=6,synchronized_cuda_matmuls=2,space_revision=args['space_revision'],
                     report_sha256='e'*64,plan_fingerprint=args['plan_fingerprint'],run_id=plan['run_id'])
    result=dict(state='completed_gpu_unverified',exit_code=0,gpu_used=None,cleanup='unknown',metrics=None,
                artifacts=[],output='',output_truncated=False,checkpoint=None)
    receipt=dict(owner='owner',source_commit=plan['commit'],run_id=plan['run_id'],result=result,
                 report_sha256='e'*64,plan_fingerprint=args['plan_fingerprint'],tensor_observation=observation)
    class Journal(dict):
        def put(self,key,data,*,skip_if_exists):
            assert skip_if_exists
            self[key]=data
            return True
    store=Journal()
    for change in [dict(commands=2049),dict(synchronized_cuda_matmuls=True),dict(synchronized_cuda_matmuls=6),
                   dict(space_revision='0'*40),dict(run_id='1'*32),dict(plan_fingerprint='2'*64),
                   dict(report_sha256='3'*64),dict(extra='forbidden')]:
        with pytest.raises(ValueError,match='invalid_hf_tensor_observation'):
            save_verified_hf_receipt(store,'owner',request,{**receipt,'tensor_observation':{**observation,**change}})
    assert not store
    save_verified_hf_receipt(store,'owner',request,receipt)
    assert read_owner_hf_receipt(store,'owner',request)==receipt


def test_tensor_runtime_matches_sites_and_rejects_runtime_drift(tmp_path,monkeypatch):
    identity = adapter.runtime_identity()
    worker = Path(__file__).resolve().parents[1]/'worker'/'owner_hf_submit.js'
    assert "const HF_EVALUATOR_DIGEST = '"+identity+"';" in worker.read_text()
    args=stage(tmp_path)
    monkeypatch.setattr(adapter,'runtime_identity',lambda:'hf-python-sha256:'+'0'*64)
    monkeypatch.setattr(adapter,'evaluate',lambda *a,**kw:pytest.fail('unexpected GPU request'))
    with args['stream'],pytest.raises(ValueError,match='unbound_tensor_runtime'):
        adapter.evaluate_verified_input(**args)
    assert not args['output_dir'].exists()


@pytest.mark.parametrize('interrupted,release_codes,retain_scratch',[
    (True,[200],True),(True,[200],False),(False,[],False),(False,[200],False),(False,[200],True),
    (False,[204],False),(False,[404],False),(False,[200,200],False)])
def test_receive_exact_evaluation_or_recover_without_replaying(tmp_path,monkeypatch,interrupted,release_codes,retain_scratch):
    args=stage(tmp_path)
    plan=args['plan']
    request=dict(approved_plan=plan,saved_plan_json=args['saved_plan_json'],plan_fingerprint=args['plan_fingerprint'],
                 owner_hf_result_request={},run_id=plan['run_id'])
    class Journal(dict):
        def put(self,key,data,*,skip_if_exists):
            assert skip_if_exists and key not in self
            self[key]=data
            return True
    store=Journal()
    grants=[]
    calls=[]
    import http.client
    import hmac
    key=bytes(range(32))
    delivered=[]
    class ClaimConnection:
        def __init__(self,host,timeout):
            assert host=='gpu-control-sites.unjuno.chatgpt.site'
        def request(self,method,path,data,headers):
            if path=='/internal/hf/evaluation-receipt':
                payload=json.loads(data)
                message='\n'.join(['gpu-control/hf-eval-receipt/v1',str(payload['issued_at']),payload['receipt_json']])
                assert hmac.compare_digest(payload['signature'],hmac.digest(key,message.encode(),'sha256').hex())
                delivered.append(json.loads(payload['receipt_json']))
                return
            assert method=='POST' and path=='/internal/hf/evaluation-claim'
            payload=json.loads(data)
            message='\n'.join(['gpu-control/hf-eval-claim/v1',plan['run_id'],args['plan_fingerprint'],
                               args['space_revision'],str(payload['issued_at'])])
            assert payload['signature']==hmac.digest(key,message.encode(),'sha256').hex()
            grants.append(payload['run_id'])
        def getresponse(self):
            self.status=200 if len(grants)==1 else 403
            return self
        def read(self,n):
            return b'{"accepted":true}'
        def close(self):
            pass
    monkeypatch.setattr(http.client,'HTTPSConnection',ClaimConnection)
    def fake_gpu(source,output,entry,arguments,*,deadline):
        (output/'metrics.json').write_text('{"score":23}')
        return {'commands':6,'synchronized_cuda_matmuls':1}
    monkeypatch.setattr(adapter,'evaluate',fake_gpu)
    monkeypatch.setitem(sys.modules,'space_probe',SimpleNamespace(probe_child_policy=lambda: {'state':'fixture_passed'}))
    import types
    class Provider:
        def release(self,code):
            return code
    with pytest.raises(RuntimeError):
        stage_transport.observe_provider_release(Provider, 'unknown')
    stage_transport.observe_provider_release(Provider, '0.52.1')
    stage_transport.observe_provider_release(Provider, '0.52.1')
    assert Provider().release(200)==200  # outside a request
    def gpu(*, duration):
        def decorate(fn):
            def invoke(*inputs):
                assert duration(*inputs)==plan['runtime_seconds']
                calls.append(1)
                result=fn(*inputs)
                for code in release_codes:
                    assert Provider().release(code)==code
                if interrupted:
                    raise TimeoutError()
                return result
            return invoke
        return decorate
    monkeypatch.setitem(sys.modules,'spaces',types.SimpleNamespace(GPU=gpu))
    import runpy
    parent=runpy.run_path(str(Path(adapter.__file__).with_name('space_parent.py')))
    # Never pass repository code to a CUDA host if the sandbox differs
    # from the web server. This test uses the mock GPU decorator above.
    with monkeypatch.context() as guards:
        guards.setattr(sys.modules['space_probe'],'probe_child_policy',lambda:{'state':'policy_unavailable'})
        guards.setattr(adapter,'evaluate',lambda *_a,**_k:pytest.fail('unrestricted model started'))
        with pytest.raises(RuntimeError,match='gpu_child_policy_unavailable'):
            parent['_compute'](None,None,None,[],__import__('time').monotonic()+10,plan['runtime_seconds'])
    calls.clear()
    monkeypatch.setitem(sys.modules,'space_parent',types.SimpleNamespace(receive_staged=parent['receive_staged']))
    import time
    transport_key=bytes(reversed(range(32)))
    deadline=time.monotonic()+30
    def receive(revision=args['space_revision'],body=None,root=tmp_path):
        return stage_transport.receive_upload(io.BytesIO(packet if body is None else body),length,
            transport_key=transport_key,claim_key=key,store=store,observed_revision=revision,
            work_root=root,deadline=deadline)
    with args['stream']:
        with pytest.raises(ValueError):
            stage_transport.stage_upload('other',request,args['descriptor'],args['stream'],
                                         transport_key=transport_key,deadline=deadline)
        length,chunks=stage_transport.stage_upload('owner',request,args['descriptor'],args['stream'],
                                                  transport_key=transport_key,deadline=deadline)
        packet=b''.join(chunks)
        assert length==len(packet)
        with pytest.raises(ValueError,match='invalid_tensor_target'):
            receive(revision='b'*40)
        for index in [4,36,-1]:
            modified=bytearray(packet)
            modified[index]^=1
            with pytest.raises(ValueError,match='invalid_stage_(authentication|digest)'):
                receive(body=modified)
        for broken in [packet[:-1],packet+b'x']:
            with pytest.raises(ValueError,match='invalid_stage_length'):
                receive(body=broken)
        with monkeypatch.context() as clock:
            later=time.time()+125
            clock.setattr(time,'time',lambda:later)
            with pytest.raises(ValueError,match='expired_stage'):
                receive()
        assert not grants
        journal=Journal()
        sends=[]
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from contextlib import contextmanager, nullcontext
        import tempfile
        @contextmanager
        def host():
            with (nullcontext(tmp_path) if retain_scratch else tempfile.TemporaryDirectory(dir=tmp_path)) as root:
                yield dict(transport_key=transport_key,claim_key=key,store=store,
                           observed_revision=args['space_revision'],work_root=Path(root),deadline=deadline)
        app=FastAPI()
        stage_transport.install_private_route(app,host_context=host)
        client=TestClient(app)
        class SpaceConnection:
            def __init__(self,host,timeout):
                assert host=='unjuno-gpu-control-owner-eval.hf.space' and timeout<=90
            def request(self,method,path,body,headers):
                assert method=='POST' and path=='/internal/owner-evaluation/v1'
                sends.append(1)
                self.response=client.post(path,content=b''.join(body),headers=headers)
                assert self.response.headers['cache-control']=='no-store'
            def getresponse(self):
                self.status=self.response.status_code
                if interrupted:
                    assert self.status==503 and not self.response.content
                    raise TimeoutError()
                return self
            def read(self,n):
                return self.response.content[:n]
            def getheader(self,name):
                return self.response.headers.get(name)
            def close(self):
                pass
        def connect(host,timeout):
            if host=='gpu-control-sites.unjuno.chatgpt.site':
                return ClaimConnection(host,timeout)
            return SpaceConnection(host,timeout)
        monkeypatch.setattr(http.client,'HTTPSConnection',connect)
        proofs=[]
        def deliver():
            return stage_transport.send_once(journal,'owner',request,args['descriptor'],args['stream'],
                transport_key=transport_key,hf_token='hf_fixture',deadline=deadline,release_proofs=proofs)
        if interrupted:
            with pytest.raises(ValueError,match='hf_delivery_uncertain'):
                deliver()
            assert deliver()['state']=='unknown'
            assert receive()=={'state':'unknown','reason':'HF_RESULT_NOT_OBSERVED'}
            assert not store
            # Fresh host after loss of scratch storage still needs the original grant.
            fresh=tmp_path/'fresh'
            fresh.mkdir()
            assert receive(root=fresh)=={'state':'unknown','reason':'HF_RESULT_NOT_OBSERVED'}
            # A retained output blocks the first duplicate locally. A wiped
            # directory still cannot consume the same D1 grant a second time.
            assert grants==[plan['run_id']]*(2 if retain_scratch else 3)
            assert len(calls)==1
        else:
            saved=deliver()
            assert saved['result']['metrics']['values']=={'score':23}
            assert receive()==saved and len(grants)==1
            assert deliver()==saved
        if release_codes==[200] and not retain_scratch and not interrupted:
            fields=['gpu-control/hf-released/v1','owner',plan['run_id'],args['plan_fingerprint'],
                    args['space_revision'],saved['report_sha256'],'6','1']
            assert proofs==[hmac.digest(key,'\n'.join(fields).encode('ascii'),'sha256').hex()]
        else:
            assert not proofs
        # A lost adapter response leaves the send marker but no local receipt.
        from owner_hf_recovery import install_receipt_route, recover_receipt
        lookup_app=FastAPI()
        install_receipt_route(lookup_app,store=store,transport_key=transport_key)
        lookup_client=TestClient(lookup_app)
        replies=[]
        class Lookup:
            def __init__(self,host,timeout):
                assert host=='unjuno-gpu-control-owner-eval.hf.space' and timeout==5
            def request(self,method,path,body,headers):
                assert method=='POST' and path=='/internal/owner-evaluation/v1/receipt'
                assert args['saved_plan_json'].encode() not in body
                response=lookup_client.post(path,content=body,headers=headers)
                assert response.status_code==200
                self.status=200
                replies.append(response.content)
            def getresponse(self):
                return self
            def read(self,n):
                return replies[0][:n] if len(replies)==2 else replies[-1][:n]
            def close(self):
                pass
        monkeypatch.setattr(http.client,'HTTPSConnection',Lookup)
        monkeypatch.setenv('HF_TOKEN','hf_fixture')
        monkeypatch.setenv('OWNER_HF_TRANSPORT_KEY',transport_key.hex())
        monkeypatch.setenv('OWNER_HF_SEPARATE_SECRET_ENABLED','true')
        monkeypatch.delenv('OWNER_HF_RECOVERY_ENABLED',raising=False)
        lost=Journal()
        marker='hf-send-v1:'+request['run_id']
        lost[marker]=journal[marker]
        assert recover_receipt(lost,'owner',request)['state']=='unknown'
        monkeypatch.setenv('OWNER_HF_RECOVERY_ENABLED','true')
        assert recover_receipt(Journal(),'owner',request)['state']=='unknown'
        with pytest.raises(ValueError):
            recover_receipt(lost,'other',request)
        assert not replies
        recovered=recover_receipt(lost,'owner',request)
        if interrupted:
            assert recovered['state']=='unknown'
        else:
            assert recovered==saved
            assert recover_receipt(lost,'owner',request)==saved
        assert len(replies)==1
        with pytest.raises(ValueError,match='invalid_hf_lookup_reply'):
            recover_receipt(Journal({marker:journal[marker]}),'owner',request)
        assert len(replies)==2
        assert delivered==([] if interrupted else [saved])
        assert len(sends)==1
    assert len(calls)==1


@pytest.mark.parametrize('status,body,accepted',[(200,b'{"accepted":true}',True),
    (200,b'{"accepted":true,"other":1}',False),(403,b'{"accepted":true}',False),(None,b'',False)])
def test_hf_claim_never_replays(monkeypatch,status,body,accepted):
    import http.client
    import hmac
    from owner_hf_plan_binding import claim_hf_execution_once
    calls=[]
    key=bytes([7])*32
    run,fp,revision='a'*32,'b'*64,'c'*40
    class Connection:
        def __init__(self,host,timeout):
            assert host=='gpu-control-sites.unjuno.chatgpt.site' and timeout==5
        def request(self,method,path,data,headers):
            assert method=='POST' and path=='/internal/hf/evaluation-claim'
            assert headers=={'Content-Type':'application/json'}
            signed='\n'.join(['gpu-control/hf-eval-claim/v1',run,fp,revision,'100'])
            assert json.loads(data)==dict(run_id=run,fingerprint=fp,revision=revision,issued_at=100,
                signature=hmac.digest(key,signed.encode(),'sha256').hex())
            calls.append('send')
        def getresponse(self):
            if status is None:
                raise TimeoutError()
            self.status=status
            return self
        def read(self,n):
            assert n==65
            return body
        def close(self):
            calls.append('close')
    monkeypatch.setattr(http.client,'HTTPSConnection',Connection)
    assert claim_hf_execution_once('owner',run,fp,revision,key=key,now=100) is accepted
    assert calls==['send','close']
