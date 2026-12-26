"""The release journal cannot create owner approval or initiate provider work."""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Lock
from types import SimpleNamespace

import pytest

from owner_hf_capacity import CONTROL_RESERVE, capacity_key, capacity_remaining
import owner_hf_dispatch as lane
from review_owner_hf_capacity import materialize, publish

NOW = 499000*3600 + 300
BUILD = 'b'*40
KEY = capacity_key(BUILD, NOW)


class Journal(dict):
    guard = Lock()

    def put(self, key, value, *, skip_if_exists):
        assert skip_if_exists
        with self.guard:
            if key in self:
                return False
            self[key] = value
            return True


def window(**change):
    record = dict(scope='owner_tensor_no_wheels_v1', owner='owner', workspace='unjuno',
                  adapter_commit=BUILD, control_plane_sha='e'*40, space_revision='a'*40,
                  image_digest='hf-python-sha256:'+'d'*64, evidence_sha256='9'*64,
                  verified_at=NOW-1, expires_at=NOW+600, covered_until=NOW+1200,
                  max_runs=2, max_seconds=30, free_seconds=60, hf_prepaid_microusd=0,
                  modal_included_microusd=1000000, modal_limit_microusd=900000,
                  modal_metered_microusd=200000, modal_billed_microusd=0,
                  outstanding_microusd=400000, safety_margin_microusd=100000,
                  control_bound_microusd=90000, additional_charge_cap_microusd=0,
                  private_space=True, security_reviewed=True, scratch_bounded=True,
                  isolation_verified=True, prepaid_extension_disabled=True,
                  recovery_verified=True, cleanup_supported=True, source_transport_verified=True,
                  no_automatic_top_up=True)
    return {**record,**change}


def request(i, **change):
    plan = dict(provider='huggingface_space', execution_kind='owner_selected_python',
                provider_resource_id='gpu-control-provider-adapter/owner_hf_evaluation',
                manifest={'task':'evaluate','python_version':'3.12','outputs':['metrics.json']},
                expected_space_revision='a'*40, control_plane_sha='e'*40, adapter_commit=BUILD,
                image_digest='hf-python-sha256:'+'d'*64, accelerator='ZeroGPU', gpu_count=1,
                runtime_seconds=30, provider_max_cost_microusd=0, max_cost_microusd=0,
                additional_charge_cap_microusd=0, paid_fallback_allowed=False,
                control_reservation_microusd=CONTROL_RESERVE, staging_and_control_cost='included_modal_credit',
                experiment_overlay={'lock_text':'# no additional wheels\n'},
                lock_sha256=hashlib.sha256(b'# no additional wheels\n').hexdigest(),
                repository='user/model', commit=f'{i:040x}')
    raw=json.dumps({**plan,**change},separators=(',',':'))
    fp=hashlib.sha256(json.dumps(['owner',raw],separators=(',',':')).encode()).hexdigest()
    return dict(run_id=f'{i:032x}', saved_plan_json=raw, plan_fingerprint=fp)


@pytest.fixture()
def journal(monkeypatch):
    for key,value in dict(OWNER_HF_SEPARATE_SECRET_ENABLED='true', OWNER_HF_RECOVERY_ENABLED='true',
                          OWNER_HF_EXPECTED_ACCOUNT='unjuno', MAP_TRAINING_CONTROL_PLANE_SHA='e'*40,
                          GPU_CONTROL_BUILD_COMMIT=BUILD,HF_TOKEN='hf_testing',
                          OWNER_HF_TRANSPORT_KEY='d'*64).items():
        monkeypatch.setenv(key,value)
    monkeypatch.setattr(lane.time,'time',lambda:NOW)
    monkeypatch.setattr(lane,'_current_receiver',lambda plan:True)
    return Journal({KEY:window()})


def test_only_preflight_binds_and_each_plan_keeps_its_own_proof(journal):
    assert lane.release(journal,'owner',request(1)) is None
    assert len(journal)==1
    for i in [1,2]:
        req=request(i)
        bound=lane.release(journal,'owner',req,allow_capacity=True)
        assert bound==lane.release(journal,'owner',req)
        assert bound==lane.release(journal,'owner',req,allow_capacity=True)
        assert bound['included_control']['run_id']==req['run_id']
        assert bound['included_control']['plan_fingerprint']==req['plan_fingerprint']
        assert bound['included_control']['available_after_reservations_microusd']==(3-i)*CONTROL_RESERVE
        assert bound['included_control']['observed_at']==NOW-1
    assert lane.release(journal,'owner',request(3),allow_capacity=True) is None
    assert len(journal)==5
    assert not any(key.startswith(('hf-send','hf-stage','hf-eval')) for key in journal)


def test_competing_plans_never_oversubscribe(journal):
    with ThreadPoolExecutor(max_workers=8) as executor:
        outcomes=list(executor.map(lambda i:lane.release(journal,'owner',request(i),allow_capacity=True),range(32)))
    assert len([o for o in outcomes if o]) == 2
    assert len(journal) == 5


def test_permitted_lock_without_final_newline_requires_its_exact_digest(journal):
    lock = '# no additional wheels'
    fields = {'experiment_overlay':{'lock_text':lock}}
    assert not lane.release(journal,'owner',request(1,**fields),allow_capacity=True)
    assert len(journal)==1
    fields['lock_sha256'] = hashlib.sha256(lock.encode()).hexdigest()
    assert lane.release(journal,'owner',request(1,**fields),allow_capacity=True)


@pytest.mark.parametrize('change',[
    {'no_automatic_top_up':False},{'modal_limit_microusd':1000001},{'outstanding_microusd':400001},
    {'hf_prepaid_microusd':1},{'modal_billed_microusd':1},{'additional_charge_cap_microusd':False},
    {'control_bound_microusd':100001},{'control_bound_microusd':0},{'free_seconds':59},
    {'expires_at':NOW+120},{'verified_at':NOW+1},{'verified_at':NOW-301},{'covered_until':NOW+1199},
    {'expires_at':NOW+3301,'covered_until':NOW+5000},{'max_runs':0},{'max_runs':True},{'max_runs':6},
    {'private_space':False},{'security_reviewed':1},{'source_transport_verified':False},
    {'prepaid_extension_disabled':False},{'workspace':'other'},{'scope':'unlimited'},
    {'owner':'other'},{'adapter_commit':'f'*40},{'space_revision':'c'*40},{'control_plane_sha':'a'*40},
    {'isolation_verified':False},{'image_digest':'hf-python-sha256:'+'a'*64},{'untrusted':True}])
def test_window_drift_or_unfunded_rejected(journal,change):
    journal[KEY]=window(**change)
    assert lane.release(journal,'owner',request(1),allow_capacity=True) is None
    assert len(journal)==1


@pytest.mark.parametrize('change',[
    {'experiment_overlay':None},{'experiment_overlay':{'lock_text':'malformed'}},{'lock_sha256':'a'*64},
    {'checkpoint_source':{}},{'runtime_seconds':31},{'control_reservation_microusd':1},
    {'adapter_commit':'e'*40},{'manifest':{'task':'evaluate','python_version':'3.12','outputs':['data']}}])
def test_unsupported_plan_keeps_credits_unused(journal,change):
    assert not lane.release(journal,'owner',request(1,**change),allow_capacity=True)
    assert len(journal)==1


def test_receiver_loss_does_not_reassign_slot_or_overwrite_invalid_grant(journal,monkeypatch):
    monkeypatch.setattr(lane,'_current_receiver',lambda plan:False)
    assert not lane.release(journal,'owner',request(1),allow_capacity=True)
    assert len(journal)==3
    req=request(2)
    target='hf-release-v2:'+req['run_id']+':'+req['plan_fingerprint']
    journal[target]={'invalid':True}
    assert not lane.release(journal,'owner',req,allow_capacity=True)
    assert journal[target]=={'invalid':True} and len(journal)==4
    assert capacity_remaining(window(),'owner',BUILD,NOW+3600) is None


def test_review_uses_actual_rates_and_refuses_to_overwrite_or_renew():
    facts=window()
    for key in ('control_bound_microusd','modal_metered_microusd','modal_billed_microusd'):
        del facts[key]
    bill=SimpleNamespace(billed_cost=0,metered_cost=Decimal('0.20'))
    rates={'cpu_hour_cost':'0.04','mem_gib_hour_cost':'0.004','egress_gib_cost':'0.05'}
    ws=SimpleNamespace(name='unjuno',billing=SimpleNamespace(summary=lambda:bill,rates=lambda:rates))
    record=materialize(facts,ws,NOW)
    assert record['modal_metered_microusd']==200000
    assert record['control_bound_microusd']==73612
    journal=Journal()
    publish(journal,record,NOW)
    with pytest.raises(ValueError): publish(journal,record,NOW)
    with pytest.raises(ValueError): publish(Journal(),record,NOW+500)
    with pytest.raises(ValueError): materialize(facts,ws,NOW+301)
    with pytest.raises(ValueError): materialize({**facts,'modal_billed_microusd':0},ws,NOW)
    bill.billed_cost=1
    with pytest.raises(ValueError): materialize(facts,ws,NOW)
    bill.billed_cost=0
    rates['cpu_hour_cost']='0.50'
    with pytest.raises(ValueError): materialize(facts,ws,NOW)
