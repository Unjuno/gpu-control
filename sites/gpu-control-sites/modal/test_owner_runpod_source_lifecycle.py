import hashlib
import json

from owner_runpod_source_lifecycle import dispatch_owner_runpod_source
from test_owner_runpod_stage_bridge import fixture


class Store:
    def __init__(self): self.data = {}
    def put(self, key, value, skip_if_exists=False):
        if skip_if_exists and key in self.data: return False
        self.data[key] = value
        return True
    def get(self, key): return self.data.get(key)


class Backend:
    def __init__(self, binding): self.starts, self.binding = 0, binding
    def start_source(self, request, *, claim, source_token=None):
        if not claim(): return {'state':'uncertain'}
        self.starts += 1
        return {'state':'preparing'}
    def inspect_source(self, request):
        return {'state':'source_ready','binding':self.binding,'cleanup':'unknown',
          'stage_stop':{'sandbox_id':'sb-12345678','commit':request['plan']['commit'],'exit_code':0}}


def setup(tmp_path):
    f=fixture(tmp_path);plan=f['plan'];owner=f['owner'];run=plan['run_id'];now=1000
    plan.update(gpu_count=1,paid=True,paid_fallback_allowed=False,provider_resource_id='endpoint-1234',
      control_plane_sha='a'*40,staging_image_id='im-12345678',staging_hourly_microusd=1000,
      staging_max_seconds=1800,estimated_staging_cost_microusd=556,estimated_provider_cost_microusd=1000,
      estimated_total_compute_microusd=1556,staging_quote_expires_at=1200,quote_expires_at=1200)
    saved=json.dumps({k:v for k,v in plan.items() if k!='run_id'},ensure_ascii=False,separators=(',',':'))
    fingerprint=hashlib.sha256(json.dumps([owner,saved],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    auth={'owner':owner,'run_id':run,'plan_fingerprint':fingerprint,'authorized_by':owner,
      'authorization_source':'chatgpt_mcp_write_confirmation','decision_record_id':f'training-plan:{run}:{fingerprint}',
      'authorization_id':'a'*32,'authorization_reference':'b'*64,'control_plane_sha':plan['control_plane_sha'],
      'target_repository':plan['repository'],'target_sha':plan['commit'],'image_digest':plan['image_digest'],
      'provider':'runpod_gpu','provider_resource_id':plan['provider_resource_id'],'gpu_count':1,
      'runtime_seconds':plan['runtime_seconds'],'max_cost_microusd':plan['max_cost_microusd'],
      'authorized_at':999,'expires_at':1100}
    args={'run_id':run,'plan_fingerprint':fingerprint,'saved_plan_json':saved,'plan':plan,
      'authorization':auth,'authorization_expires_at':1100,'staging_budget_reservation':{'run_id':run,
      'plan_fingerprint':fingerprint,'source':'owner_selected_training','reserved_microusd':556}}
    return f,args,now


def test_exact_authorized_source_stage_is_once_only_and_status_recovers(tmp_path):
    f,args,now=setup(tmp_path);store=Store();backend=Backend(f['stage_binding'])
    call=lambda tool,value:dispatch_owner_runpod_source(store,backend,f['owner'],tool,value,
        admission_enabled=True,image_id='im-12345678',now=now)
    assert call('training_submit',args)=={'state':'preparing'}
    assert call('training_submit',args)=={'state':'uncertain'}
    assert backend.starts==1
    status={k:v for k,v in args.items() if k in ('run_id','plan_fingerprint','saved_plan_json')}
    status['approved_plan']=args['plan']
    assert call('training_status',status)=={'state':'staging','phase':'source_ready','stage_binding':f['stage_binding'],
      'stage_stop':{'sandbox_id':'sb-12345678','commit':args['plan']['commit'],'exit_code':0}}


def test_closed_admission_and_unverified_budget_do_not_start(tmp_path):
    f,args,now=setup(tmp_path);store=Store();backend=Backend(f['stage_binding'])
    def call(value,enabled=True,image='im-12345678'):
        return dispatch_owner_runpod_source(store,backend,f['owner'],'training_submit',value,
            admission_enabled=enabled,image_id=image,now=now)
    assert call({**args,'staging_budget_reservation':None})['reason']=='OWNER_RUNPOD_SOURCE_BUDGET_UNVERIFIED'
    assert call(args,image='im-87654321')['reason']=='OWNER_RUNPOD_SOURCE_BUDGET_UNVERIFIED'
    assert call({**args,'authorization':{**args['authorization'],'authorized_by':'other'}})['reason']=='TRAINING_AUTHORIZATION_EXPIRED'
    assert backend.starts==0 and store.data=={}


def test_disabled_admission_fences_creation_and_status_recovers_rejection(tmp_path):
    f,args,now=setup(tmp_path);store=Store();backend=Backend(f['stage_binding'])
    def call(tool,value,enabled):
        return dispatch_owner_runpod_source(store,backend,f['owner'],tool,value,
            admission_enabled=enabled,image_id='im-12345678',now=now)
    rejected={'state':'blocked','reason':'OWNER_RUNPOD_SOURCE_ADMISSION_DISABLED'}
    assert call('training_submit',args,False)==rejected
    status={k:v for k,v in args.items() if k in ('run_id','plan_fingerprint','saved_plan_json')}
    status['approved_plan']=args['plan']
    assert call('training_status',status,True)==rejected
    import pytest
    with pytest.raises(ValueError,match='runpod_source_identity_mismatch'):
        call('training_submit',args,True)
    assert backend.starts==0


def test_disabled_admission_cannot_claim_no_allocation_after_prior_start(tmp_path):
    f,args,now=setup(tmp_path);store=Store();backend=Backend(f['stage_binding'])
    def call(enabled):
        return dispatch_owner_runpod_source(store,backend,f['owner'],'training_submit',args,
            admission_enabled=enabled,image_id='im-12345678',now=now)
    assert call(True)=={'state':'preparing'}
    assert call(False)=={'state':'uncertain'}
    assert backend.starts==1


def test_adapter_routes_runpod_to_the_separate_gated_source_stage(tmp_path, monkeypatch):
    import provider_adapter as adapter
    f,args,_=setup(tmp_path);store=Store();backend=Backend(f['stage_binding'])
    monkeypatch.setattr(adapter,'submission_store',store)
    monkeypatch.setattr(adapter,'_owner_runpod_input_backend',lambda:backend)
    monkeypatch.setenv('MODAL_IMAGE_ID','im-12345678')
    monkeypatch.delenv('OWNER_RUNPOD_SOURCE_STAGE_ENABLED',raising=False)
    result=adapter._dispatch_custom_training(f['owner'],'training_submit',args,holder_id='fc-test')
    assert result=={'state':'blocked','reason':'OWNER_RUNPOD_SOURCE_ADMISSION_DISABLED'}
    assert backend.starts==0 and len(store.data)==1


def test_verified_source_capacity_failure_survives_lost_response_without_another_source_or_gpu(tmp_path):
    f,args,now=setup(tmp_path)
    store=Store()
    backend=Backend(f['stage_binding'])
    receipt={'state':'blocked','reason':'RUNPOD_DEPENDENCY_SIZE_EXCEEDED'}
    backend.inspect_source=lambda _:receipt
    call=lambda tool,value:dispatch_owner_runpod_source(store,backend,f['owner'],tool,value,
        admission_enabled=True,image_id='im-12345678',now=now)
    status={k:v for k,v in args.items() if k in ('run_id','plan_fingerprint','saved_plan_json')}
    status['approved_plan']=args['plan']
    assert call('training_status',status)=={'state':'uncertain'}
    assert call('training_submit',args)=={'state':'preparing'}
    assert call('training_status',status)==receipt
    backend.inspect_source=lambda _:1/0
    assert call('training_status',status)==receipt
    assert call('training_submit',args)=={'state':'uncertain'}
    assert backend.starts==1
