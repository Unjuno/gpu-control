import pytest

import owner_kaggle_verify_entrypoint as worker
from custom_training_sandbox import create_owner_kaggle_verify_sandbox


RUN = 'a' * 32
SOURCE = 'b' * 64
WHEELS = 'c' * 64
BINDING = 'd' * 64


def test_verifier_checks_scopes_and_binds_result_without_exposing_token(monkeypatch):
    monkeypatch.setattr(worker, '_read_only_personal_scopes', lambda api, owner: owner == 'example')
    calls = []
    def verify(api, **kwargs):
        calls.append(kwargs)
        return {'state':'verified','dataset_id':f'example/gc-source-{RUN}', 'version':1,
                'private':True,'status':'ready','binding_verified':True,'source_sha256':SOURCE,'wheelhouse_sha256':WHEELS}
    result = worker.verify_once(object(), owner='example',run_id=RUN,source_sha256=SOURCE,
        wheelhouse_sha256=WHEELS,binding_sha256=BINDING,runtime_seconds=300,
        max_total_bytes=1024**3,verify=verify,clock=lambda:100)
    assert calls[0]['deadline'] == 390
    assert calls[0]['max_total_bytes'] == 1024**3
    assert result['binding_sha256'] == BINDING and result['state'] == 'verified'
    assert 'token' not in str(result)
    monkeypatch.setattr(worker, '_read_only_personal_scopes', lambda *_: False)
    with pytest.raises(ValueError,match='read_only_scope_unverified'):
        worker.verify_once(object(), owner='example',run_id=RUN,source_sha256=SOURCE,
            wheelhouse_sha256=WHEELS,binding_sha256=BINDING,runtime_seconds=300,
            max_total_bytes=1024**3,verify=lambda *_a,**_k:pytest.fail('must not read'))


def test_verifier_refuses_mismatched_receipt(monkeypatch):
    monkeypatch.setattr(worker, '_read_only_personal_scopes', lambda *_: True)
    with pytest.raises(ValueError,match='dataset_verification_invalid'):
        worker.verify_once(object(), owner='example',run_id=RUN,source_sha256=SOURCE,
            wheelhouse_sha256=WHEELS,binding_sha256=BINDING,runtime_seconds=300,
            max_total_bytes=1024**3,verify=lambda *_a,**_k:{'state':'verified','dataset_id':'other'})


def test_fixed_sandbox_binds_plan_budget_and_uses_only_read_secret():
    plan={'run_id':RUN,'provider':'kaggle','execution_kind':'owner_selected_python','kaggle_owner':'example',
          'paid_fallback_allowed':False,'provider_max_cost_microusd':0,'staging_runtime_seconds':600,
          'dataset_upload_runtime_seconds':60,'kernel_push_runtime_seconds':60,
          'dataset_verification_runtime_seconds':300,'dataset_source_wheel_bytes_limit':1024**3,
          'staging_hourly_microusd':100,'estimated_total_sandbox_cost_microusd':32,
          'max_cost_microusd':100,'staging_max_cost_microusd':100}
    ticket={'run_id':RUN,'dataset_id':f'example/gc-source-{RUN}','dataset_version':1,
            'source_sha256':SOURCE,'wheelhouse_sha256':WHEELS,'binding_sha256':BINDING}
    sent=[]
    def create(*args,**kwargs): sent.append((args,kwargs));return 'sandbox'
    assert create_owner_kaggle_verify_sandbox(plan,ticket,app='app',image='image',create=create,
        kaggle_read_secret='read-secret') == 'sandbox'
    args, options=sent[0]
    assert args == ('python','/root/site-modal/owner_kaggle_verify_entrypoint.py')
    assert options['timeout'] == 300 and options['runtime'] == 'gvisor'
    assert options['secrets'] == ['read-secret'] and 'token' not in str(options['env']).lower()
    assert options['tags']['gpu-control-binding'] == BINDING
    assert 'GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN' not in options['env']
    assert create_owner_kaggle_verify_sandbox(plan,ticket,app='app',image='image',create=create,
        kaggle_read_secret='temporary-secret',ephemeral_admin=True) == 'sandbox'
    assert sent[-1][1]['secrets'] == ['temporary-secret']
    assert sent[-1][1]['env']['GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN'] == 'true'
    extended={**plan,'dataset_upload_runtime_seconds':300,'estimated_total_sandbox_cost_microusd':39}
    assert create_owner_kaggle_verify_sandbox(extended,ticket,app='app',image='image',create=create,
        kaggle_read_secret='read-secret') == 'sandbox'
    for changed in ({'estimated_total_sandbox_cost_microusd':23}, {'max_cost_microusd':31},
                    {'dataset_source_wheel_bytes_limit':5*1024**3}, {'paid_fallback_allowed':True}):
        with pytest.raises(ValueError,match='invalid_kaggle_verification_sandbox'):
            create_owner_kaggle_verify_sandbox({**plan,**changed},ticket,app='app',image='image',
                create=create,kaggle_read_secret='read-secret')
    assert len(sent) == 3
