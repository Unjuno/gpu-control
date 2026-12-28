import assert from 'node:assert/strict';
import test from 'node:test';
import { verifyOwnerRunpodOffer } from '../worker/owner_runpod_offer.js';

function fixture() {
  const digest='sha256:'+'a'.repeat(64),image='ghcr.io/unjuno/owner@'+digest;
  return {now:1000,gpuId:'NVIDIA T4',gpuPoolId:'T4_POOL',
    plan:{provider:'runpod_gpu',execution_kind:'owner_selected_python',gpu_profile:'T4',gpu_count:1,
      provider_resource_id:'owner_123',image,image_digest:digest,quote_expires_at:1100,runtime_seconds:120,
      max_cost_microusd:100000,configured_max_hourly_microusd:500000,paid:true,paid_fallback_allowed:false,
      staging_image_id:'im-12345678',staging_hourly_microusd:10000,staging_quote_expires_at:1100,
      staging_max_seconds:1800,estimated_staging_cost_microusd:5556,
      provider_charge_hard_capped:false,estimated_billable_seconds:545},
    endpoint:{id:'owner_123',type:'QUEUE',image,gpu:{count:1,pools:['T4_POOL']},
      workers:{min:0,max:1,idleTimeout:5,initTimeout:420},timeout:30000,ports:[],networkVolumes:[],
      mounts:{network:[],global:[],external:[]},args:'',env:{GPU_CONTROL_IMAGE_DIGEST:digest,GPU_CONTROL_OWNER_CALLBACKS_ENABLED:'true'}},
    catalog:{gpus:[{id:'NVIDIA T4',pool:'T4_POOL',price:{serverless:0.4}}]}};
}

test('verifies a matching owner endpoint and catalog price without claiming a hard cap',()=>{
  assert.deepEqual(verifyOwnerRunpodOffer(fixture()),{provider:'runpod_gpu',gpu_profile:'T4',
    hourly_microusd:400000,estimated_cost_microusd:60556,observed_at:1000,provider_charge_hard_capped:false});
});

test('rejects endpoints with wrong image, mounts, credentials, worker counts, or GPU pool',()=>{
  for (const modify of [
    x=>x.endpoint.image='elsewhere/owner@sha256:'+'b'.repeat(64),
    x=>x.endpoint.networkVolumes=['volume'], x=>x.endpoint.env.SECRET='never-allowed',
    x=>delete x.endpoint.workers.initTimeout, x=>x.endpoint.workers.initTimeout=421,
    x=>x.endpoint.workers.min=1, x=>x.endpoint.gpu.pools=['OTHER_POOL'],
    x=>x.endpoint.env.GPU_CONTROL_OWNER_CALLBACKS_ENABLED='false',
  ]) {const input=fixture();modify(input);assert.throws(()=>verifyOwnerRunpodOffer(input),/OFFER_UNVERIFIED/);}
});

test('rejects stale or mismatched plans, missing or excessive prices and ambiguous catalog entries',()=>{
  for (const modify of [
    x=>x.plan.quote_expires_at=1000, x=>x.plan.max_cost_microusd=1,
    x=>x.plan.provider_charge_hard_capped=true, x=>x.gpuId='NVIDIA L4',
    x=>x.catalog.gpus[0].price.serverless=0.51, x=>x.catalog.gpus=[],
    x=>x.catalog.gpus.push({...x.catalog.gpus[0]}),
    x=>x.catalog.gpus.push({id:'NVIDIA L4',pool:'T4_POOL',price:{serverless:2}}),
    x=>x.catalog.gpus.push({id:'unknown',price:{serverless:0.4}}),
    x=>x.plan.estimated_billable_seconds=120,
  ]) {const input=fixture();modify(input);assert.throws(()=>verifyOwnerRunpodOffer(input),/OFFER_UNVERIFIED/);}
});

test('includes CPU preparation in the same ceiling and refuses unknown preparation costs',()=>{
  const input=fixture();
  input.plan.max_cost_microusd=65000;
  assert.throws(()=>verifyOwnerRunpodOffer(input),/OFFER_UNVERIFIED/);
  const missing=fixture();missing.plan.staging_hourly_microusd=null;
  assert.throws(()=>verifyOwnerRunpodOffer(missing),/OFFER_UNVERIFIED/);
});

test('accepts one eligible GPU at the full pool maximum and rejects placement or rate drift',()=>{
  const input=fixture();
  delete input.endpoint.ports;
  input.endpoint.gpu.excludedTypes=['NVIDIA other'];
  input.catalog.gpus.push({id:'NVIDIA other',pool:'T4_POOL',price:{serverless:0.4}});
  input.catalog.gpus.push({id:'CPU-only GPU entry',pool:null,price:{}});
  assert.equal(verifyOwnerRunpodOffer(input).hourly_microusd,400000);
  input.catalog.gpus[1].price.serverless=0.5;
  assert.equal(verifyOwnerRunpodOffer(input).hourly_microusd,500000);
  for (const p of [null,0,0.500001,'0.4']) {
    input.catalog.gpus[1].price.serverless=p;
    assert.throws(()=>verifyOwnerRunpodOffer(input),/OFFER_UNVERIFIED/);
  }
  input.catalog.gpus[1].price.serverless=0.4;
  input.catalog.gpus.push({id:'NVIDIA new GPU',pool:'T4_POOL',price:{serverless:0.4}});
  assert.throws(()=>verifyOwnerRunpodOffer(input),/OFFER_UNVERIFIED/);
});

test('rejects ambiguous exclusions and explicitly exposed ports or external mounts',()=>{
  for (const modify of [
    x=>x.endpoint.gpu.excludedTypes=['NVIDIA T4'],
    x=>x.endpoint.gpu.excludedTypes=['not-in-pool'],
    x=>x.endpoint.gpu.excludedTypes=['NVIDIA T4','NVIDIA T4'],
    x=>x.endpoint.ports=['8888/http'],
    x=>x.endpoint.mounts.external=[{id:'external'}],
    x=>delete x.endpoint.mounts.external,
    x=>x.endpoint.mounts.unexpected=[{id:'external'}],
    x=>x.endpoint.registry='registry-secret-id',
    x=>x.endpoint.entrypoint=['/bin/sh'],
    x=>x.endpoint.cmd=['-c','unexpected'],
  ]) {const input=fixture();modify(input);assert.throws(()=>verifyOwnerRunpodOffer(input),/OFFER_UNVERIFIED/);}
});

test('explicit null inherits the same initialization allowance as 420s at dispatch',()=>{
  const input=fixture();
  input.endpoint.workers.initTimeout=null;
  assert.deepEqual(verifyOwnerRunpodOffer(input),verifyOwnerRunpodOffer(fixture()));
  delete input.endpoint.workers.initTimeout;
  assert.throws(()=>verifyOwnerRunpodOffer(input));
});

for (const [profile,id,pool] of [
  ['RTX 3090','NVIDIA GeForce RTX 3090','AMPERE_24'],
  ['RTX A5000','NVIDIA RTX A5000','AMPERE_24'],
  ['RTX A4000','NVIDIA RTX A4000','AMPERE_16'],
  ['A40','NVIDIA A40','AMPERE_48'],
  ['RTX A6000','NVIDIA RTX A6000','AMPERE_48'],
  ['RTX 4090','NVIDIA GeForce RTX 4090','ADA_24'],
]) {
  test('only the approved '+profile+' may be eligible even within a shared price pool',()=>{
    const x=fixture();
    x.gpuId=x.catalog.gpus[0].id=id;
    x.gpuPoolId=x.catalog.gpus[0].pool=x.endpoint.gpu.pools[0]=pool;
    x.plan.gpu_profile=profile;
    assert.equal(verifyOwnerRunpodOffer(x).gpu_profile,profile);
    for (const other of [id+' Ti',id+' ',id+'\n','NVIDIA L4','NVIDIA A5000','NVIDIA RTX 4090D']) {
      x.gpuId=x.catalog.gpus[0].id=other;
      assert.throws(()=>verifyOwnerRunpodOffer(x),/OFFER_UNVERIFIED/);
    }
    x.gpuId=x.catalog.gpus[0].id=id;
    x.catalog.gpus.push({...x.catalog.gpus[0],id:profile==='A40'?'NVIDIA RTX A6000':'NVIDIA L4'});
    assert.throws(()=>verifyOwnerRunpodOffer(x),/OFFER_UNVERIFIED/);
  });
}
