import {reviewedBound,prepaidFixture} from '../prototypes/runpod_funding_fixture.js';
import assert from 'node:assert/strict';
import test from 'node:test';
import { buildOwnerRunpodDraft,matchesRunpodRelease } from './owner_runpod_plan.js';

const now=1000;
const env={OWNER_RUNPOD_WORKER_IMAGE:'example/owner@sha256:'+'a'.repeat(64),OWNER_RUNPOD_ENDPOINT_ID:'endpoint-1234',
  OWNER_RUNPOD_GPU_PROFILE:'T4',OWNER_RUNPOD_MAX_HOURLY_MICROUSD:'500000',
  OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT:'1600',MAP_TRAINING_CONTROL_PLANE_SHA:'b'.repeat(40)};
const manifest={schema_version:1,task:'train',python_version:'3.12',entrypoint:'train.py',
  dependencies_lock:'requirements.lock',arguments:['--steps','5'],gpu_profiles:['T4'],outputs:['metrics.json','checkpoints']};
const preview={blocking_reason:'OWNER_RUNPOD_ADAPTER_NOT_READY',machine_state:{provider:'runpod_gpu',
  registration_id:'c'.repeat(32),execution_spec_id:'d'.repeat(32),repository:'Unjuno/model',commit:'e'.repeat(40),
  manifest_sha256:'f'.repeat(64),dependency_lock:{path:'requirements.lock',sha256:'0'.repeat(64)},
  manifest,source_readiness:{ready:true},requested_runtime_seconds:120,requested_max_cost_microusd:100000}};

test('owner RunPod draft pins source, separate worker image, GPU and a non-guaranteed price estimate',()=>{
  const plan=buildOwnerRunpodDraft(env,preview,now);
  assert.equal(plan.provider,'runpod_gpu');assert.equal(plan.commit,preview.machine_state.commit);
  assert.equal(plan.provider_resource_id,'endpoint-1234');assert.equal(plan.gpu_profile,'T4');
  assert.equal(plan.image_digest,'sha256:'+'a'.repeat(64));assert.equal(plan.price_source,'operator_configured_maximum');
  assert.equal(plan.provider_charge_hard_capped,false);assert.equal(plan.paid,true);
  assert.equal(plan.estimated_provider_cost_microusd,Math.ceil(500000*(120+420+5)/3600));
  assert.deepEqual(plan.command,['python','train.py','--steps','5']);
});

test('draft rejects stale or missing configuration, incompatible source and insufficient ceiling',()=>{
  assert.equal(buildOwnerRunpodDraft({},preview,now),null);
  assert.equal(buildOwnerRunpodDraft({...env,OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT:'999'},preview,now),null);
  assert.equal(buildOwnerRunpodDraft({...env,OWNER_RUNPOD_GPU_PROFILE:'L4'},preview,now),null);
  assert.equal(buildOwnerRunpodDraft(env,{...preview,machine_state:{...preview.machine_state,requested_max_cost_microusd:1}},now),null);
  assert.equal(buildOwnerRunpodDraft(env,{...preview,machine_state:{...preview.machine_state,manifest:{...manifest,python_version:'3.13'}}},now),null);
  assert.equal(buildOwnerRunpodDraft(env,{...preview,machine_state:{...preview.machine_state,source_readiness:{ready:false}}},now),null);
});

test('inline overlay remains attached to the exact draft',()=>{
  const overlay={manifest_json:'{}',lock_text:'lock'};
  const plan=buildOwnerRunpodDraft(env,{...preview,machine_state:{...preview.machine_state,experiment_overlay:overlay}},now);
  assert.deepEqual(plan.experiment_overlay,overlay);
});

test('preparation CPU and GPU estimates share the requested ceiling',()=>{
  const priced={...env,OWNER_RUNPOD_STAGE_IMAGE_ID:'im-12345678',
    OWNER_TRAINING_STAGING_HOURLY_MICROUSD:'10000',OWNER_TRAINING_QUOTE_EXPIRES_AT:'1500'};
  const plan=buildOwnerRunpodDraft(priced,preview,now);
  assert.equal(plan.staging_max_seconds,1800);
  assert.equal(plan.estimated_staging_cost_microusd,5556);
  assert.equal(plan.estimated_total_compute_microusd,plan.estimated_provider_cost_microusd+5556);
  assert.equal(buildOwnerRunpodDraft({...priced,OWNER_TRAINING_STAGING_HOURLY_MICROUSD:'50000'},preview,now),null);
  assert.equal(buildOwnerRunpodDraft(env,preview,now).estimated_staging_cost_microusd,null);
});

test('live pool pricing can only back a fresh image-bound draft, never a release',()=>{
  const digest='sha256:'+'a'.repeat(64);
  const settings={...env,OWNER_RUNPOD_CATALOG_DRAFT_ENABLED:'true',
    OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT:undefined,
    OWNER_RUNPOD_WORKER_IMAGE:'ghcr.io/unjuno/gpu-control-runpod-owner@'+digest};
  const snapshot={observed_at:now,eligible_count:1,observed_gpu_profile:'T4',owner_image_digest:digest,
    max_observed_hourly_microusd:500000,worker_budget_matches:true,shared_pool:true};
  const build=(change={},config={})=>buildOwnerRunpodDraft({...settings,...config},{...preview,
    machine_state:{...preview.machine_state,owner_endpoint_access:'verified',pool_observation:{...snapshot,...change}}},now);
  assert.equal(build().quote_expires_at,86400);
  assert.equal(build().provider_charge_hard_capped,false);
  assert.equal(build({worker_budget_matches:false,initialization_assumption_only:true}).provider_charge_hard_capped,false);
  assert.equal(build({worker_budget_matches:false,initialization_assumption_only:true},{OWNER_RUNPOD_RELEASE_ENABLED:'true'}),null);
  for (const change of [{worker_budget_matches:false},{worker_budget_matches:undefined},{observed_at:now-61},{observed_at:now+1},{eligible_count:2},{observed_gpu_profile:'L4'},
    {owner_image_digest:'sha256:'+'b'.repeat(64)},{max_observed_hourly_microusd:500001}]) assert.equal(build(change),null);
  assert.equal(build({},{OWNER_RUNPOD_RELEASE_ENABLED:'true'}),null);
  assert.equal(buildOwnerRunpodDraft(settings,preview,now),null);
});

test('paid release requires a newly bound plan and the same operator quote',()=>{
  const live={...env,OWNER_RUNPOD_RELEASE_ENABLED:'true',OWNER_RUNPOD_STAGE_IMAGE_ID:'im-12345678',
    OWNER_TRAINING_STAGING_HOURLY_MICROUSD:'10000',OWNER_TRAINING_QUOTE_EXPIRES_AT:'1500'};
  const draft=buildOwnerRunpodDraft(live,preview,now);
  assert.equal(matchesRunpodRelease(live,draft,now),false);
  live.OWNER_RUNPOD_COST_EVIDENCE=reviewedBound(draft,now);
  const plan=buildOwnerRunpodDraft(live,preview,now);
  for (const change of [{automatic_retries:undefined},{automatic_retries:1},{automatic_retries:null},
    {control_and_transfer_microusd:undefined},{restart_microusd:null},{storage_microusd:100000},
    {covered_until:1800},{observed_at:now+1},{expires_at:now},{provider_charge_hard_capped:false},
    {auto_top_up:true},{overage_allowed:true},{prepaid_reserved:false},{endpoint_id:'other'},
    {staging_microusd:0},{evidence_sha256:'9'.repeat(64)}])
    assert.equal(matchesRunpodRelease({...live,OWNER_RUNPOD_COST_EVIDENCE:reviewedBound(plan,now,change)},plan,now),false);
  assert.equal(matchesRunpodRelease(live,{...plan,provider_charge_hard_capped:false},now),false);
  assert.equal(matchesRunpodRelease(live,{...draft,provider_charge_hard_capped:true,release_bound:true},now),false);
  assert.equal(matchesRunpodRelease(live,draft,now),false);
  assert.equal(matchesRunpodRelease(live,plan,now),true);
  for (const change of [{OWNER_RUNPOD_CATALOG_DRAFT_ENABLED:'true'},{OWNER_RUNPOD_MAX_HOURLY_MICROUSD:'499999'},
      {OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT:'1601'},{OWNER_RUNPOD_RELEASE_ENABLED:'false'},
      {OWNER_RUNPOD_STAGE_IMAGE_ID:'im-87654321'},{OWNER_TRAINING_STAGING_HOURLY_MICROUSD:'10002'},
      {OWNER_TRAINING_QUOTE_EXPIRES_AT:'1501'},{MAP_TRAINING_CONTROL_PLANE_SHA:'6'.repeat(40)}])
    assert.equal(matchesRunpodRelease({...live,...change},plan,now),false);
  for (const change of [{release_bound:undefined},{price_source:'catalog_estimate'}])
    assert.equal(matchesRunpodRelease(live,{...plan,...change},now),false);
  assert.equal(matchesRunpodRelease(live,plan,1601),false);
});

test('prepaid exposure binds one source, balance, time, provider and reviewed worker separately from the reservation',()=>{
  const live={...env,OWNER_RUNPOD_RELEASE_ENABLED:'true',OWNER_RUNPOD_STAGE_IMAGE_ID:'im-12345678',
    OWNER_RUNPOD_WORKER_IMAGE:'ghcr.io/unjuno/gpu-control-runpod-owner@sha256:'+'a'.repeat(64),
    OWNER_TRAINING_STAGING_HOURLY_MICROUSD:'10000',OWNER_TRAINING_QUOTE_EXPIRES_AT:'6000',
    OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT:'6000'};
  const draft=buildOwnerRunpodDraft(live,preview,now), amount=15000000;
  const settings=patch=>({...live,OWNER_RUNPOD_COST_EVIDENCE:prepaidFixture(draft,now,patch)});
  const funded=buildOwnerRunpodDraft(settings(),preview,now,amount);
  assert.equal(funded.release_bound,true);
  assert.equal(funded.provider_charge_hard_capped,false);
  assert.equal(funded.funding.maximum_prepaid_exposure_microusd,amount);
  assert.equal(funded.funding.maximum_total_microusd,undefined);
  assert.equal(matchesRunpodRelease(settings(),funded,now),true);
  for (const exposure of [undefined,null,'15000000',amount-1,amount+1,-1,Number.NaN])
    assert.equal(buildOwnerRunpodDraft(settings(),preview,now,exposure).release_bound,false);
  for (const patch of [{auto_top_up:true},{overage_allowed:true},{automatic_retries:0},{outstanding_microusd:1},
      {provider_charge_hard_capped:true},{prepaid_only:false},{paid_fallback_allowed:true},{expires_at:now},
      {observed_at:now+1},{expires_at:now+3601},{covered_until:now+2000},{covered_until:100000},
      {balance_microusd:amount-1},{modal_included_remaining_microusd:100001},{modal_control_margin_microusd:0},
      {endpoint_id:'other'},{image_digest:'sha256:'+'f'.repeat(64)},{gpu_profile:'L4'},{stage_image:'im-other'},
      {runtime_seconds:121},{commit:'1'.repeat(40)},{repository:'other/model'},{entrypoint:'unseen.py'},
      {manifest_sha256:'0'.repeat(64)},{lock_sha256:'1'.repeat(64)},{large_input_worker_digest:draft.image_digest},
      {compute_reservation_microusd:1},{hourly_microusd:1},{task:'evaluate'}]) {
    assert.equal(buildOwnerRunpodDraft(settings(patch),preview,now,amount).release_bound,false,JSON.stringify(patch));
    assert.equal(matchesRunpodRelease(settings(patch),funded,now),false);
  }
  assert.equal(matchesRunpodRelease(settings(),funded,funded.funding.expires_at),false);
  assert.equal(matchesRunpodRelease(settings(),{...funded,provider_charge_hard_capped:true},now),false);
  assert.equal(matchesRunpodRelease(settings(),{...funded,commit:'1'.repeat(40)},now),false);
  assert.equal(matchesRunpodRelease(settings(),draft,now),false);
});
