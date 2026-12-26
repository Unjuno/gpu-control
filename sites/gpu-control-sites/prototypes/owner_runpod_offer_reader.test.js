import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { sha256Hex } from '../worker/sha256.js';
import { observeOwnerRunpodPool, readOwnerRunpodOffer } from '../worker/owner_runpod_offer_reader.js';

async function fixture() {
  const sqlite=new DatabaseSync(':memory:');
  sqlite.exec('CREATE TABLE training_plans(owner_id TEXT,id TEXT,fingerprint TEXT,plan_json TEXT,dispatch_claimed_at INTEGER)');
  const digest='sha256:'+'a'.repeat(64),image='ghcr.io/unjuno/owner@'+digest,runId='f'.repeat(32),owner='owner';
  const plan={provider:'runpod_gpu',execution_kind:'owner_selected_python',gpu_profile:'T4',gpu_count:1,
    provider_resource_id:'owner_123',image,image_digest:digest,quote_expires_at:1100,runtime_seconds:120,
    max_cost_microusd:100000,configured_max_hourly_microusd:500000,paid:true,paid_fallback_allowed:false,
    staging_image_id:'im-12345678',staging_hourly_microusd:10000,staging_quote_expires_at:1100,
    staging_max_seconds:1800,estimated_staging_cost_microusd:5556,
    provider_charge_hard_capped:false,estimated_billable_seconds:545};
  const json=JSON.stringify(plan),planFingerprint=await sha256Hex(JSON.stringify([owner,json]));
  sqlite.prepare('INSERT INTO training_plans VALUES(?,?,?,?,?)').run(owner,runId,planFingerprint,json,100);
  const DB={prepare(sql){return {bind(...args){return {async first(){return sqlite.prepare(sql).get(...args)||null;}};}};}};
  const env={DB,OWNER_RUNPOD_ENDPOINT_ID:'owner_123',OWNER_RUNPOD_WORKER_IMAGE:image,OWNER_RUNPOD_GPU_PROFILE:'T4',
    OWNER_RUNPOD_GPU_ID:'NVIDIA T4',OWNER_RUNPOD_GPU_POOL_ID:'T4_POOL',RUNPOD_READ_API_KEY:'test-key-with-enough-characters'};
  const endpoint={id:'owner_123',type:'QUEUE',image,gpu:{count:1,pools:['T4_POOL']},workers:{min:0,max:1,idleTimeout:5,initTimeout:420},
    timeout:30000,ports:[],networkVolumes:[],mounts:{network:[],global:[],external:[]},args:'',
    env:{GPU_CONTROL_IMAGE_DIGEST:digest,GPU_CONTROL_OWNER_CALLBACKS_ENABLED:'true'}};
  const catalog={gpus:[{id:'NVIDIA T4',pool:'T4_POOL',price:{serverless:0.4}}]};
  return {sqlite,env,input:{owner,runId,planFingerprint,clock:()=>1000000},endpoint,catalog};
}

test('reads only fixed RunPod management endpoints for the bound owner and plan',async()=>{
  const f=await fixture(),urls=[];
  try {
    const fetchImpl=async(url,init)=>{urls.push(url);assert.equal(init.method,'GET');assert.equal(init.redirect,'manual');
      return new Response(JSON.stringify(url.endsWith('/catalog/gpus')?f.catalog:f.endpoint));};
    const result=await readOwnerRunpodOffer(f.env,{...f.input,fetchImpl});
    assert.equal(result.hourly_microusd,400000);assert.equal(result.provider_charge_hard_capped,false);
    assert.deepEqual(urls.sort(),['https://api.runpod.io/v2/catalog/gpus','https://api.runpod.io/v2/serverless/owner_123']);
    assert.equal(JSON.stringify(result).includes(f.env.RUNPOD_READ_API_KEY),false);
    await assert.rejects(readOwnerRunpodOffer(f.env,{...f.input,owner:'other',fetchImpl}),/RUN_NOT_FOUND/);
    assert.equal(urls.length,2);
  } finally {f.sqlite.close();}
});

test('mismatch, expired quote, redirects and provider errors cannot produce an offer',async()=>{
  const f=await fixture();let calls=0;
  try {
    const fetchImpl=async(url)=>{calls++;return new Response(JSON.stringify(url.endsWith('/catalog/gpus')?f.catalog:f.endpoint));};
    await assert.rejects(readOwnerRunpodOffer({...f.env,OWNER_RUNPOD_ENDPOINT_ID:'different'}, {...f.input,fetchImpl}),/OFFER_UNAVAILABLE/);
    assert.equal(calls,0);
    await assert.rejects(readOwnerRunpodOffer(f.env,{...f.input,clock:()=>1100000,fetchImpl}),/OFFER_UNAVAILABLE/);
    const redirect=async()=>new Response(null,{status:302,headers:{location:'https://example.com'}});
    await assert.rejects(readOwnerRunpodOffer(f.env,{...f.input,fetchImpl:redirect}),/OFFER_UNAVAILABLE/);
  } finally {f.sqlite.close();}
});

test('owner profile resolves exactly one candidate in a four-member pool without overriding explicit pins',async()=>{
  const f=await fixture();
  try {
    const env={...f.env};
    delete env.OWNER_RUNPOD_GPU_ID;
    delete env.OWNER_RUNPOD_GPU_POOL_ID;
    for (const id of ['other1','other2','other3'])
      f.catalog.gpus.push({id,pool:'T4_POOL',price:{serverless:0.45}});
    f.endpoint.gpu.excludedTypes=['other1','other2','other3'];
    const fetchImpl=async(url,options)=>{
      assert.equal(options.method,'GET');
      return Response.json(url.endsWith('/catalog/gpus')?f.catalog:f.endpoint);
    };
    const read=(config=env)=>readOwnerRunpodOffer(config,{...f.input,fetchImpl});
    const offer=await read();
    assert.equal(offer.gpu_profile,'T4');
    assert.equal(offer.hourly_microusd,450000);
    assert.equal(offer.provider_charge_hard_capped,false);
    await assert.rejects(read({...env,OWNER_RUNPOD_GPU_ID:'NVIDIA T4'}),/OFFER_UNAVAILABLE/);
    await assert.rejects(read({...f.env,OWNER_RUNPOD_GPU_POOL_ID:'WRONG'}),/OFFER_UNAVAILABLE/);
    f.catalog.gpus[0].id='NVIDIA L4';
    await assert.rejects(read(),/OFFER_UNAVAILABLE/);
    f.catalog.gpus[0].id='NVIDIA T4';
    f.endpoint.gpu.excludedTypes.pop();
    await assert.rejects(read(),/OFFER_UNAVAILABLE/);
  } finally { f.sqlite.close(); }
});

test('preview checks actual dispatch constraints without returning endpoint values',async()=>{
  for (const [mutate,expected] of [
    [()=>{},'matched'],
    [e=>e.timeout=30001,'execution_timeout'],
    [e=>e.mounts.global.push('private-marker'),'storage_or_ports'],
    [e=>e.env.EXTRA='private-marker','worker_environment'],
    [e=>e.cmd=['private-marker'],'startup_command'],
    [e=>e.workers.max=2,'worker_budget'],
    [(_,env)=>env.OWNER_RUNPOD_GPU_ID='private-marker','target_mismatch'],
  ]) {
    const {env,sqlite,endpoint,catalog}=await fixture();
    try {
      endpoint.image=env.OWNER_RUNPOD_WORKER_IMAGE='ghcr.io/unjuno/gpu-control-runpod-owner@'+endpoint.env.GPU_CONTROL_IMAGE_DIGEST;
      mutate(endpoint,env);
      const result=await observeOwnerRunpodPool(env,async(url,opts)=>{
        assert.equal(opts.method,'GET');
        return Response.json(url.endsWith('/catalog/gpus')?catalog:endpoint);
      });
      assert.equal(result.endpoint_configuration,expected);
      assert.ok(!JSON.stringify(result).includes('private-marker'));
    } finally {sqlite.close();}
  }
});
