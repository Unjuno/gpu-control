"""Interactive billing review is opt-in and never authorizes a GPU."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from decimal import Decimal
import json
from types import SimpleNamespace

import pytest

import owner_hf_billing as billing
import owner_hf_review as review
import provider_adapter as adapter
from owner_hf_capacity import coverage_status
from review_interactive_hf import record_once, stop, validate_decision
from test_owner_hf_capacity import BUILD, KEY, NOW, Journal, journal, lane, request, window

START = datetime(2026,12,1,tzinfo=timezone.utc)
END = datetime(2027,1,1,tzinfo=timezone.utc)


def policy(**kwargs):
    flags = {k:True for k in review.REVIEW_FLAGS}
    value = dict(scope='owner_interactive_tensor_30s_v1', owner='owner', workspace='unjuno',
                 adapter_commit=BUILD, control_plane_sha='e'*40, space_revision='a'*40,
                 image_digest='hf-python-sha256:'+'d'*64, evidence_sha256='9'*64,
                 owner_approval_sha256='5'*64, cycle_start=int(START.timestamp()),
                 cycle_end=int(END.timestamp()), reviewed_at=NOW-1, until=int(END.timestamp()),
                 modal_limit_microusd=30_000_000, modal_included_microusd=30_000_000,
                 outstanding_microusd=2_000_000, safety_margin_microusd=1_000_000, **flags)
    return {**value,**kwargs}


def workspace(metered=1,billed=0):
    summary=SimpleNamespace(metered_cost=metered,billed_cost=billed,start=START,end=END)
    return SimpleNamespace(name='unjuno',billing=SimpleNamespace(summary=lambda:summary,
        rates=lambda:dict(cpu_hour_cost=Decimal('0.04730'),mem_gib_hour_cost=Decimal('0.00800'),
                          egress_gib_cost=Decimal('0.04000'))))


@pytest.fixture
def interactive(monkeypatch,journal):
    del journal[KEY]
    record_once(journal,policy(),workspace(),NOW)
    monkeypatch.setattr(review,'current_measurements',lambda record:billing.modal_charges(workspace()))
    return journal


def test_ordinary_manual_window_never_rolls_over(journal):
    observed=lambda _:pytest.fail('manual allocation must not fall through')
    assert coverage_status(journal,'owner',BUILD,NOW)=='window_checked_at_submit'
    for i in range(1,4):
        reply=lane.release(journal,'owner',request(i),allow_capacity=True,observe=observed)
        assert bool(reply)==(i<3)
    assert coverage_status(journal,'owner',BUILD,NOW)=='exhausted'
    del journal[KEY]
    assert coverage_status(journal,'owner',BUILD,NOW)=='review_required'
    assert not lane.release(journal,'owner',request(5),allow_capacity=True,observe=observed)


@pytest.mark.parametrize('change',[
    {'private_space':False},{'security_reviewed':False},{'owner':'other'},{'workspace':'other'},
    {'owner_approval_sha256':None},{'extra':True},{'adapter_commit':'f'*40},{'no_automatic_top_up':1},
    {'prepaid_extension_disabled':False},{'safety_margin_microusd':999999},
    {'outstanding_microusd':30_000_000},{'outstanding_microusd':False},
    {'cycle_end':NOW+4000},{'cycle_start':NOW},{'until':int(END.timestamp())+1},
    {'reviewed_at':NOW+1},{'until':NOW+719},{'modal_limit_microusd':30_000_001},
    {'modal_included_microusd':10_000_000},{'control_plane_sha':'z'*40}])
def test_review_rejects_scope_drift(journal,change):
    del journal[KEY]
    journal[review.review_key(BUILD)] = policy(**change)
    assert coverage_status(journal,'owner',BUILD,NOW)=='review_required'
    assert not lane.release(journal,'owner',request(1),allow_capacity=True,
                            observe=lambda _:pytest.fail('unapproved account read'))


def test_review_does_not_renew_or_reactivate(interactive):
    with pytest.raises(ValueError): record_once(interactive,policy(),workspace(),NOW)
    assert not review.current_review(interactive,'owner',BUILD,int(END.timestamp()))
    assert not review.current_review(interactive,'other',BUILD,NOW)
    assert not review.current_review(interactive,'owner','5'*40,NOW)
    assert not lane.release(interactive,'owner',request(1))
    assert not lane.release(interactive,'owner',request(1),allow_capacity=True)
    assert lane.release(interactive,'owner',request(1),allow_capacity=True,observe=lambda _:60)
    assert lane.release(interactive,'owner',request(1))
    stop(interactive,BUILD,NOW)
    assert not lane.release(interactive,'owner',request(1))
    assert coverage_status(interactive,'owner',BUILD,NOW)=='review_required'
    with pytest.raises(ValueError): record_once(interactive,policy(),workspace(),NOW)


def test_daily_ceiling_survives_concurrency_and_each_receipt_is_short_lived(interactive):
    assert coverage_status(interactive,'owner',BUILD,NOW)=='live_checks_required'
    assert coverage_status(interactive,'owner',BUILD,NOW+3280)=='hour_ending'
    def attempt(i):
        return lane.release(interactive,'owner',request(i),allow_capacity=True,observe=lambda _:30)
    with ThreadPoolExecutor(max_workers=10) as pool:
        replies=list(filter(bool,pool.map(attempt,range(1,33))))
    assert len(replies)==5
    assert all(r['included_control']['expires_at']==NOW+480 for r in replies)
    assert len({r['plan_fingerprint'] for r in replies})==5
    assert coverage_status(interactive,'owner',BUILD,NOW)=='exhausted'
    assert KEY not in interactive


def test_same_plan_race_never_consumes_another_slot(interactive):
    def attempt(_):
        return lane.release(interactive,'owner',request(55),allow_capacity=True,observe=lambda _:30)
    with ThreadPoolExecutor(max_workers=10) as pool:
        replies=list(filter(bool,pool.map(attempt,range(32))))
    assert replies and all(r==replies[0] for r in replies)
    assert sum(':slot:' in k for k in interactive)==1
    assert sum(k.startswith('hf-release-v2:') for k in interactive)==1


def test_live_drift_and_missing_customer_proof_stop_without_spending(interactive,monkeypatch):
    def attempt():
        return lane.release(interactive,'owner',request(33),allow_capacity=True,observe=lambda _:30)
    for change in ({'modal_billed_microusd':1},{'modal_metered_microusd':29_999_999},
                   {'control_bound_microusd':100001}):
        monkeypatch.setattr(review,'current_measurements',lambda _: {**billing.modal_charges(workspace()),**change})
        assert attempt() is None and len(interactive)==1


@pytest.mark.parametrize('obs',[None,-1,True,25,29,30.5,315360001])
def test_invalid_quota_never_binds(interactive,obs):
    assert not lane.release(interactive,'owner',request(3),allow_capacity=True,observe=lambda _:obs)
    assert len(interactive)==1


@pytest.mark.parametrize('change',[{'runtime_seconds':31},{'control_plane_sha':'7'*40},
    {'expected_space_revision':'0'*40},{'image_digest':'hf-python-sha256:'+'b'*64}])
def test_check_scope_before_reading_accounts(interactive,change):
    assert not lane.release(interactive,'owner',request(5,**change),allow_capacity=True,
                            observe=lambda _:pytest.fail('wrong scope'))


def test_hour_ending_stops_before_quota_or_account_reads(interactive):
    plan = json.loads(request(33)['saved_plan_json'])
    def no_read(_):
        pytest.fail('no usable proof can be issued in the final 120 seconds')
    for now in (NOW+3180, NOW+3299):
        assert coverage_status(interactive,'owner',BUILD,now)=='hour_ending'
        assert review.checked_window(interactive,'owner',plan,BUILD,now,no_read) is None


def test_charges_and_staleness_block_issuance():
    for ws in (workspace(metered=28),workspace(billed=1)):
        with pytest.raises(ValueError): validate_decision(policy(),ws,NOW)
    with pytest.raises(ValueError): validate_decision(policy(reviewed_at=NOW-301),workspace(),NOW)
    with pytest.raises(ValueError): billing.modal_charges(workspace(),cycle=(1,2))
    bad=workspace()
    bad.billing.rates=lambda:{'mem_gib_hour_cost':0,'cpu_hour_cost':0,'egress_gib_cost':0}
    with pytest.raises(ValueError): billing.modal_charges(bad)


@pytest.mark.parametrize('response,status,expected',[
    ({'billingMode':'prepaid','balanceUsd':0.0,'balances':[]},200,True),
    ({'billingMode':'prepaid','balanceUsd':0,'balances':[{'balanceUsd':0}]},200,True),
    ({'billingMode':'prepaid','balanceUsd':0,'balances':[{'balanceUsd':1}]},200,False),
    ({'billingMode':'prepaid','balanceUsd':0,'balances':[],'autoRecharge':True},200,False),
    ({'billingMode':'prepaid','balanceUsd':False,'balances':[]},200,False),
    ({'billingMode':'postpaid','balanceUsd':0,'balances':[]},200,False),
    ({'billingMode':'prepaid','balanceUsd':0.001,'balances':[]},200,False),
    ({'billingMode':'prepaid','balanceUsd':0},200,False),({},403,False),({},302,False),
    ({'billingMode':'prepaid','balanceUsd':0,'balances':[],'oversized':'x'*65536},200,False)])
def test_personal_credits_read_is_bounded(monkeypatch,response,status,expected):
    observed=[]
    class Reader:
        def __init__(self,host,timeout):
            assert host=='huggingface.co' and timeout==4
        def request(self,method,path,headers):
            assert method=='GET' and path=='/api/settings/billing/credits'
            assert set(headers)=={'Authorization','Accept'}
            observed.append('read')
        def getresponse(self):
            return SimpleNamespace(status=status,read=lambda n:json.dumps(response).encode()[:n])
        def close(self):
            observed.append('closed')
    monkeypatch.setenv('HF_TOKEN','fixture')
    monkeypatch.setattr(billing.http.client,'HTTPSConnection',Reader)
    assert billing.empty_prepaid_account() is expected
    assert observed==['read','closed']


def test_mandatory_read_is_shared_and_status_cannot_trigger_it(interactive,monkeypatch):
    monkeypatch.setattr(adapter,'submission_store',interactive)
    calls=[]
    def observe(args,*,observed_seconds):
        calls.append(args)
        observed_seconds.append(60)
        return {'machine_state':{'owner_hf_readiness':dict(quota_state='sufficient',
            configured_account_match=True,receipt_channel='receiver_verified',space_stage='RUNNING',
            zero_gpu_configured=True,space_revision='a'*40)}}
    monkeypatch.setattr(adapter,'_dispatch_owner_hf_readiness',observe)
    assert adapter._owner_hf_coverage_status('owner')['state']=='live_checks_required'
    assert not calls and len(interactive)==1
    r=adapter._owner_hf_release_check('owner',request(77))
    assert r['status']=='ok' and len(calls)==1
    assert r['machine_state']['owner_hf_readiness']['quota_state']=='sufficient'
    assert 'owner_approval_sha256' not in json.dumps(r)
    assert lane.release(interactive,'owner',request(77)) and len(calls)==1


@pytest.mark.parametrize("legacy", [False, True])
def test_fresh_cycle_needs_new_review_and_preserves_history(journal, legacy):
    del journal[KEY]
    old_key = review.review_key(BUILD) if legacy else review.cycle_review_key(BUILD,NOW)
    journal[old_key] = policy()
    assert review.current_review(journal, 'owner', BUILD, NOW) == policy()
    with pytest.raises(ValueError, match='decision_unavailable'):
        record_once(journal,policy(),workspace(),NOW)

    january = int(END.timestamp()) + 60
    feb = datetime(2027,2,1,tzinfo=timezone.utc)
    assert not review.current_review(journal, 'owner', BUILD, january)
    assert coverage_status(journal, 'owner', BUILD, january) == 'review_required'
    new = policy(cycle_start=int(END.timestamp()), cycle_end=int(feb.timestamp()),
                 until=int(feb.timestamp()), reviewed_at=january)
    ws = workspace()
    with pytest.raises(ValueError):
        record_once(journal,new,ws,january)  # The bill is still from December.
    live = ws.billing.summary()
    live.start,live.end = END,feb
    ws.billing.summary = lambda: live
    record_once(journal,new,ws,january)
    assert review.current_review(journal, 'owner', BUILD, january) == new
    assert journal[old_key] == policy()
    with pytest.raises(ValueError, match='decision_unavailable'):
        record_once(journal,new,ws,january)
    stop(journal,BUILD,january)
    assert not review.current_review(journal, 'owner', BUILD, january)
    assert not review.current_review(journal, 'owner', BUILD, NOW)


def test_legacy_stop_or_damaged_record_cannot_be_replaced(journal):
    del journal[KEY]
    key = review.review_key(BUILD)
    for invalid in [policy(until=NOW-1), {}, {'cycle_end':1}, policy(cycle_end=0)]:
        journal[key] = invalid
        with pytest.raises(ValueError, match='decision_unavailable'):
            record_once(journal,policy(),workspace(),NOW)
    journal[key] = policy()
    stop(journal,BUILD,NOW)
    del journal[key]
    with pytest.raises(ValueError, match='decision_unavailable'):
        record_once(journal,policy(),workspace(),NOW)
    assert not review.current_review(journal, 'owner', BUILD, NOW)
