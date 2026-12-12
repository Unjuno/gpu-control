from owner_runpod_describe_lifecycle import dispatch_owner_runpod_describe
from test_owner_runpod_source_lifecycle import Store, setup


class Backend:
    def __init__(self): self.starts=0
    def start(self,request,*,claim):
        assert request['mode']=='describe'
        if not claim(): return {'state':'uncertain'}
        self.starts+=1
        return {'state':'preparing'}
    def inspect(self,request):
        return {'state':'described','metadata':{'commit':request['plan']['commit']},'cleanup':'unknown',
          'stage_stop':{'sandbox_id':'sb-12345678','commit':request['plan']['commit'],'exit_code':0}}


def test_describe_only_starts_once_and_status_observes_exact_source(tmp_path):
    f,args,now=setup(tmp_path);store=Store();backend=Backend()
    args['runpod_describe_ticket']={'stage_binding':f['stage_binding'],'source_sandbox_id':'sb-source123'}
    args['authorization_dispatch_at']=now
    call=lambda tool,value:dispatch_owner_runpod_describe(store,backend,f['owner'],tool,value,
        admission_enabled=True,image_id='im-12345678',now=now)
    assert call('training_submit',args)=={'state':'preparing'}
    assert call('training_submit',args)=={'state':'uncertain'}
    assert backend.starts==1
    status={k:v for k,v in args.items() if k in ('run_id','plan_fingerprint','saved_plan_json','runpod_describe_ticket')}
    status['approved_plan']=args['plan']
    result=call('training_status',status)
    assert result['phase']=='inputs_described' and result['input_metadata']['commit']==args['plan']['commit']
    assert result['stage_stop']['exit_code']==0


def test_describe_requires_admission_authorization_and_budget(tmp_path):
    f,args,now=setup(tmp_path);store=Store();backend=Backend()
    args['runpod_describe_ticket']={'stage_binding':f['stage_binding'],'source_sandbox_id':'sb-source123'}
    args['authorization_dispatch_at']=now
    def call(value,enabled=True,image='im-12345678'):
        return dispatch_owner_runpod_describe(store,backend,f['owner'],'training_submit',value,
            admission_enabled=enabled,image_id=image,now=now)
    assert call(args,False)['reason']=='OWNER_RUNPOD_SOURCE_ADMISSION_DISABLED'
    assert call({**args,'staging_budget_reservation':None})['reason']=='OWNER_RUNPOD_SOURCE_BUDGET_UNVERIFIED'
    assert call(args,image='im-87654321')['reason']=='OWNER_RUNPOD_SOURCE_BUDGET_UNVERIFIED'
    assert call({**args,'authorization':{**args['authorization'],'authorized_by':'other'}})['reason']=='TRAINING_AUTHORIZATION_EXPIRED'
    assert backend.starts==0 and store.data=={}


def test_description_metadata_is_sealed_in_retained_worker_result(monkeypatch):
    import provider_adapter as adapter
    from types import SimpleNamespace
    monkeypatch.setattr(adapter,'_auth_key',lambda:('test-key',b'x'*32))
    monkeypatch.setattr(adapter.modal,'current_function_call_id',lambda:'fc-12345678')
    args={'run_id':'a'*32,'plan_fingerprint':'b'*64}
    metadata={'repository':'owner/private','commit':'c'*40,'source':{'sha256':'d'*64}}
    stop={'sandbox_id':'sb-12345678','commit':'c'*40,'exit_code':0}
    monkeypatch.setattr(adapter,'_open_custom_worker',lambda _:('owner','training_status',args))
    monkeypatch.setattr(adapter,'_dispatch_custom_training',lambda *a,**k:{'state':'staging',
      'phase':'inputs_described','input_metadata':metadata,'stage_stop':stop})
    saved=adapter._run_custom_training_worker({})
    assert 'owner/private' not in repr(saved) and 'd'*64 not in repr(saved)
    assert 'sealed_input_metadata' in saved['result'] and 'input_metadata' not in saved['result']
    monkeypatch.setattr(adapter,'_seal_custom_worker',lambda *a:{})
    monkeypatch.setattr(adapter,'custom_training_worker',SimpleNamespace(spawn=lambda *_:
      SimpleNamespace(object_id='fc-12345678',get=lambda **_:saved)))
    assert adapter._call_custom_training_worker('owner','training_status',args)['input_metadata']==metadata


def test_consumed_authorization_continues_only_until_the_preparation_deadline(tmp_path):
    f,args,dispatch_at=setup(tmp_path)
    args['runpod_describe_ticket']={'stage_binding':f['stage_binding'],'source_sandbox_id':'sb-source123'}
    args['authorization_dispatch_at']=dispatch_at
    backend=Backend()
    result=dispatch_owner_runpod_describe(Store(),backend,f['owner'],'training_submit',args,
        admission_enabled=True,image_id='im-12345678',now=1200)
    assert result=={'state':'preparing'} and backend.starts==1
    later=Backend()
    result=dispatch_owner_runpod_describe(Store(),later,f['owner'],'training_submit',args,
        admission_enabled=True,image_id='im-12345678',now=dispatch_at+1800)
    assert result['reason']=='TRAINING_AUTHORIZATION_EXPIRED' and later.starts==0
