import base64
import copy
import pytest

from owner_runpod_upload_lifecycle import dispatch_owner_runpod_upload
from test_owner_runpod_source_lifecycle import Store, setup


class Backend:
    def __init__(self): self.starts=0;self.secrets=[]
    def start(self,request,*,claim,stage_secret):
        assert request['mode']=='upload'
        if not claim(): return {'state':'uncertain'}
        self.starts+=1;self.secrets.append(stage_secret)
        return {'state':'preparing'}
    def inspect(self,request):
        return {'state':'staged','source_sha256':request['worker_plan']['source_sha256'],
          'wheelhouse_sha256':'e'*64,'cleanup':'unknown',
          'stage_stop':{'sandbox_id':'sb-12345678','commit':request['plan']['commit'],'exit_code':0}}


def test_upload_uses_one_run_secret_without_writing_it_to_the_journal(tmp_path):
    f,args,now=setup(tmp_path);store=Store();backend=Backend();secret='a'*32
    args.update(runpod_upload_ticket={'stage_binding':f['stage_binding'],'worker_plan':f['worker_plan'],
      'worker_fingerprint':f['worker_fingerprint']},runpod_stage_key_b64=base64.b64encode(secret.encode()).decode(),
      authorization_dispatch_at=now)
    call=lambda tool,value:dispatch_owner_runpod_upload(store,backend,f['owner'],tool,value,
        admission_enabled=True,image_id='im-12345678',secret_factory=lambda data:data,now=now)
    assert call('training_submit',args)=={'state':'preparing'}
    assert call('training_submit',args)=={'state':'uncertain'}
    assert backend.starts==1 and backend.secrets[0]['GPU_CONTROL_RUNPOD_STAGE_KEY_B64']==args['runpod_stage_key_b64']
    assert args['runpod_stage_key_b64'] not in repr(store.data)
    status={k:v for k,v in args.items() if k in ('run_id','plan_fingerprint','saved_plan_json','runpod_upload_ticket')}
    status['approved_plan']=args['plan']
    result=call('training_status',status)
    assert result['phase']=='inputs_uploaded' and result['input_metadata']['commit']==args['plan']['commit']
    assert result['stage_stop']['exit_code']==0


def test_upload_rejects_wrong_worker_binding_and_invalid_secret(tmp_path):
    f,args,now=setup(tmp_path);store=Store();backend=Backend()
    ticket={'stage_binding':f['stage_binding'],'worker_plan':f['worker_plan'],'worker_fingerprint':f['worker_fingerprint']}
    args.update(runpod_upload_ticket=ticket,runpod_stage_key_b64='bad',authorization_dispatch_at=now)
    call=lambda value:dispatch_owner_runpod_upload(store,backend,f['owner'],'training_submit',value,
        admission_enabled=True,image_id='im-12345678',secret_factory=lambda data:data,now=now)
    with pytest.raises(ValueError,match='invalid_runpod_upload_key'): call(args)
    wrong=copy.deepcopy(args);wrong['runpod_upload_ticket']['worker_plan']['commit']='0'*40
    with pytest.raises(ValueError,match='invalid_runpod_upload_identity'): call(wrong)
    assert backend.starts==0 and store.data=={}
