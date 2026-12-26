import { bindFixture, reviewedBound } from '../prototypes/runpod_funding_fixture.js';
import { matchesRunpodFunding, ownerRunpodFunding } from '../worker/owner_runpod_funding.js';
import { NO_WHEELS, evaluationManifest } from '../worker/standalone_evaluation.js';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { sha256Hex } from '../worker/sha256.js';
import { completeOwnerRunpodExternalStaging, prepareOwnerRunpodWorkerEnvelope } from '../worker/owner_runpod_worker_envelope.js';
import { stageOwnerRunpodInput } from '../worker/owner_runpod_input_stage.js';
import { submitOwnerRunpodOnce } from '../worker/owner_runpod_submit_once.js';
import { createOwnerRunpodSender } from '../worker/owner_runpod_transport.js';
import { submitVerifiedOwnerRunpod } from '../worker/owner_runpod_verified_submit.js';

async function fixture({externalStaging=false,large=false}={}) {
  const sqlite=new DatabaseSync(':memory:');
  sqlite.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,
    expires_at INTEGER,dispatch_claimed_at INTEGER,dispatch_rejection TEXT,cancelled_at INTEGER,
    cancel_requested_at INTEGER,provider_result_json TEXT,cleanup_confirmed_at INTEGER,provider_observation_json TEXT);
    CREATE TABLE training_authorizations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,authorized_by TEXT,
      consumed_at INTEGER,authorized_at INTEGER,expires_at INTEGER);`);
  for (const file of ['0067_owner_runpod_execution_claims.sql','0068_owner_runpod_claim_credentials.sql',
      '0070_owner_runpod_inputs.sql','0072_owner_runpod_submissions.sql','0073_owner_runpod_submission_observation.sql',
      '0084_owner_runpod_large_inputs.sql'])
    sqlite.exec(readFileSync(new URL(`../drizzle/${file}`,import.meta.url),'utf8'));
  const owner='owner',runId='f'.repeat(32),endpointId='endpoint_123',now=110;
  const plan={execution_kind:'owner_selected_python',provider:'runpod_gpu',provider_resource_id:endpointId,
    repository:'Unjuno/model',commit:'a'.repeat(40),manifest_sha256:'b'.repeat(64),lock_sha256:'c'.repeat(64),
    dependencies_lock:'requirements.lock',gpu_profile:'T4',runtime_seconds:120,max_cost_microusd:10000,
    image_digest:'sha256:'+'d'.repeat(64),image:'ghcr.io/unjuno/owner@sha256:'+'d'.repeat(64),gpu_count:1,
    quote_expires_at:200,configured_max_hourly_microusd:50000,paid:true,paid_fallback_allowed:false,
    staging_image_id:'im-12345678',staging_hourly_microusd:1000,staging_quote_expires_at:200,
    staging_max_seconds:1800,estimated_staging_cost_microusd:556,
    provider_charge_hard_capped:false,estimated_billable_seconds:545,manifest:{schema_version:1,task:'train',python_version:'3.12',
      entrypoint:'train.py',dependencies_lock:'requirements.lock',outputs:['metrics.json','checkpoints'],gpu_profiles:['T4']}};
  const fundingEnv=bindFixture(plan,now);
  if (large) {
    fundingEnv.OWNER_RUNPOD_COST_EVIDENCE=reviewedBound(plan,now,{
      large_input_worker_digest:plan.image_digest,wheelhouse_limit_bytes:4*1024**3});
    plan.funding=ownerRunpodFunding(fundingEnv,plan,now);
  }
  const json=JSON.stringify(plan),planFingerprint=await sha256Hex(JSON.stringify([owner,json]));
  sqlite.prepare('INSERT INTO training_plans VALUES(?,?,?,?,200,100,NULL,NULL,NULL,NULL,NULL,NULL)').run(runId,owner,planFingerprint,json);
  sqlite.prepare('INSERT INTO training_authorizations VALUES(?,?,?,?,100,99,150)').run(runId,owner,planFingerprint,owner);
  const db={prepare(sql){return {bind(...args){return {async first(){return sqlite.prepare(sql).get(...args)||null;}};}};}};
  const env={...fundingEnv,DB:db,RUNPOD_STATE_KEY_B64:Buffer.alloc(32,8).toString('base64'),BUCKET:{async put(_key,body){return {size:body.length};}}};
  const source=new TextEncoder().encode('source'),wheelhouse=new TextEncoder().encode('wheelhouse');
  const staged={repository:plan.repository,commit:plan.commit,manifest_sha256:plan.manifest_sha256,lock_sha256:plan.lock_sha256,
    wheelhouse_digest:'e'.repeat(64),source:{sha256:await sha256Hex(source),size_bytes:source.length,body:source},
    wheelhouse:{sha256:await sha256Hex(wheelhouse),size_bytes:wheelhouse.length,body:wheelhouse}};
  const envelope=await prepareOwnerRunpodWorkerEnvelope(env,{owner,runId,planFingerprint,staged,now,externalStaging});
  return {sqlite,env,staged,plan,input:{owner,runId,planFingerprint,endpointId,envelope,now,clock:()=>now*1000}};
}

test('external staging cannot submit until both immutable inputs are ready',async()=>{
  const f=await fixture({externalStaging:true});let sends=0;
  try {
    await assert.rejects(submitOwnerRunpodOnce(f.env,{...f.input,send:async()=>{sends++;return {id:'job_1234',status:'IN_QUEUE'};}}),/RUNPOD_SUBMISSION_INVALID/);
    assert.equal(sends,0);
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM owner_runpod_submissions').get().n,0);
  } finally {f.sqlite.close();}
});

for (const large of [false,true])
test('external upload becomes submit-ready only after both exact receipts, extended='+large,async()=>{
  const f=await fixture({externalStaging:true,large});let sends=0;
  try {
    const {owner,runId,planFingerprint,envelope,now}=f.input;
    const finish=()=>completeOwnerRunpodExternalStaging(f.env,{owner,runId,planFingerprint,
      staged:f.staged,envelope,now,plan:f.plan});
    assert.deepEqual(await finish(),{state:'pending'});
    for(const kind of ['source','wheelhouse']) {
      const item=f.staged[kind];
      await stageOwnerRunpodInput(f.env,{owner,runId,planFingerprint,workerPlan:envelope.plan,
        workerFingerprint:envelope.plan_fingerprint,ownerBindingSha256:envelope.plan.owner_binding_sha256,
        kind,sha256:item.sha256,sizeBytes:item.size_bytes,body:item.body,now,largeInputs:large});
      if(kind==='source') assert.deepEqual(await finish(),{state:'pending'});
    }
    const wrong={...f.staged,wheelhouse:{...f.staged.wheelhouse,sha256:'0'.repeat(64)}};
    assert.deepEqual(await completeOwnerRunpodExternalStaging(f.env,{owner,runId,planFingerprint,
      staged:wrong,envelope,now}),{state:'pending'});
    const completed=await finish();assert.equal(completed.state,'ready');
    const result=await submitOwnerRunpodOnce(f.env,{...f.input,envelope:completed.envelope,
      send:async()=>{sends++;return {id:'job_1234',status:'IN_QUEUE'};}});
    assert.equal(result.state,'accepted');assert.equal(sends,1);
  } finally {f.sqlite.close();}
});

test('one exact owner plan produces only one provider submission',async()=>{
  const f=await fixture();let sends=0;
  try {
    const send=async (endpoint,body)=>{sends++;assert.equal(endpoint,f.input.endpointId);
      assert.equal(body.input.plan.run_id,f.input.runId);return {id:'job_1234',status:'IN_QUEUE'};};
    const results=await Promise.all([submitOwnerRunpodOnce(f.env,{...f.input,send}),submitOwnerRunpodOnce(f.env,{...f.input,send})]);
    assert.deepEqual(results.map(r=>r.state).sort(),['accepted','not_sent']);assert.equal(sends,1);
    assert.equal(f.sqlite.prepare('SELECT state FROM owner_runpod_submissions').get().state,'accepted');
  } finally {f.sqlite.close();}
});

test('lost response is fenced and never automatically retried',async()=>{
  const f=await fixture();let sends=0;
  try {
    const send=async()=>{sends++;throw new Error('response lost');};
    assert.deepEqual(await submitOwnerRunpodOnce(f.env,{...f.input,send}),{state:'uncertain'});
    assert.deepEqual(JSON.parse(f.sqlite.prepare('SELECT provider_observation_json FROM training_plans').get().provider_observation_json),
      {state:'uncertain',observed_at:f.input.now});
    assert.deepEqual(await submitOwnerRunpodOnce(f.env,{...f.input,send}),{state:'not_sent'});
    assert.equal(sends,1);assert.equal(f.sqlite.prepare('SELECT state FROM owner_runpod_submissions').get().state,'sending');
  } finally {f.sqlite.close();}
});

test('claimed plan reaches the owner endpoint once with its bounded worker payload',async()=>{
  const f=await fixture();let calls=0;
  try {
    const config={...f.env,OWNER_RUNPOD_ENDPOINT_ID:f.input.endpointId,
      OWNER_RUNPOD_WORKER_IMAGE:'ghcr.io/unjuno/owner@sha256:'+'d'.repeat(64),
      RUNPOD_READ_API_KEY:'test-only-read-with-enough-characters',RUNPOD_OWNER_API_KEY:'test-secret-with-enough-characters'};
    const send=createOwnerRunpodSender(config,{fetchImpl:async(url,init)=>{
      calls++;assert.equal(url,'https://api.runpod.ai/v2/endpoint_123/run');
      const value=JSON.parse(init.body);assert.equal(value.input.plan.run_id,f.input.runId);
      assert.deepEqual(value.policy,{executionTimeout:120000,ttl:540000});
      return new Response(JSON.stringify({id:'job_1234',status:'IN_QUEUE'}));
    }});
    assert.equal((await submitOwnerRunpodOnce(f.env,{...f.input,send})).state,'accepted');
    assert.equal((await submitOwnerRunpodOnce(f.env,{...f.input,send})).state,'not_sent');
    assert.equal(calls,1);
  } finally {f.sqlite.close();}
});

test('verified dispatcher checks the bound endpoint and fresh quote before sending once',async()=>{
  const f=await fixture();let calls=[];
  try {
    const config={...f.env,OWNER_RUNPOD_ENDPOINT_ID:f.input.endpointId,OWNER_RUNPOD_GPU_PROFILE:'T4',
      OWNER_RUNPOD_GPU_ID:'NVIDIA T4',OWNER_RUNPOD_GPU_POOL_ID:'T4_POOL',
      OWNER_RUNPOD_WORKER_IMAGE:'ghcr.io/unjuno/owner@sha256:'+'d'.repeat(64),
      RUNPOD_READ_API_KEY:'test-only-read-with-enough-characters',RUNPOD_OWNER_API_KEY:'test-secret-with-enough-characters'};
    const endpoint={id:f.input.endpointId,type:'QUEUE',image:config.OWNER_RUNPOD_WORKER_IMAGE,
      gpu:{count:1,pools:['T4_POOL']},workers:{min:0,max:1,idleTimeout:5,initTimeout:420},timeout:30000,
      ports:[],networkVolumes:[],mounts:{network:[],global:[],external:[]},args:'',env:{
        GPU_CONTROL_IMAGE_DIGEST:'sha256:'+'d'.repeat(64),GPU_CONTROL_OWNER_CALLBACKS_ENABLED:'true'}};
    const inventory={workers:[],summary:{total:0,running:0,idle:0,initializing:0,throttled:0,unhealthy:0}};
    const fetchImpl=async(url,init)=>{calls.push({url,method:init.method});
      if(url.endsWith('/workers')) return Response.json(inventory);
      if(url.endsWith('/health')) return Response.json({jobs:{inQueue:0,inProgress:0},workers:{running:0}});
      if(url.endsWith('/v2/catalog/gpus')) return new Response(JSON.stringify({gpus:[{id:'NVIDIA T4',pool:'T4_POOL',price:{serverless:0.04}}]}));
      if (url.includes('/v2/serverless/')) return new Response(JSON.stringify(endpoint));
      return new Response(JSON.stringify({id:'job_1234',status:'IN_QUEUE'}));};
    const input={...f.input,fetchImpl,clock:()=>110000};delete input.endpointId;
    for (const jobs of [{inQueue:1,inProgress:0},{inQueue:0,inProgress:1},{}]) {
      const denied=await submitVerifiedOwnerRunpod(config,{...input,fetchImpl:(url,init)=>
        url.endsWith('/health') ? Response.json({jobs,workers:{running:0}}) : fetchImpl(url,init)});
      assert.equal(denied.state,'not_sent');
      assert.equal(calls.filter(c=>c.method==='POST').length,0);
      assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM owner_runpod_submissions').get().n,0);
    }
    const listed=(status,version=4,isStale=false)=>({
      endpointVersion:4,workers:[{status,version,isStale}],
      summary:{...inventory.summary,total:1,[status.toLowerCase()]:1}});
    for (const check of [()=>new Response(null,{status:403}),()=>Response.json({workers:[{}],
      summary:{...inventory.summary,total:1,idle:1}}),
      ...[listed('THROTTLED'),listed('INITIALIZING'),listed('RUNNING'),listed('UNHEALTHY'),
        listed('IDLE',3),listed('IDLE',4,true)].map(v=>()=>Response.json(v))]) {
      const denied=await submitVerifiedOwnerRunpod(config,{...input,fetchImpl:(url,init)=>
        url.endsWith('/workers') ? check() : fetchImpl(url,init)});
      assert.equal(denied.state,'not_sent');
      assert.equal(calls.filter(c=>c.method==='POST').length,0);
      assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM owner_runpod_submissions').get().n,0);
    }
    // A current, stopped IDLE row is not a running worker.
    Object.assign(inventory,listed('IDLE'));
    const result=await submitVerifiedOwnerRunpod(config,input);
    assert.equal(result.state,'accepted');assert.equal(result.offer.hourly_microusd,40000);
    assert.equal(calls.filter(call=>call.method==='POST').length,1);
    const duplicate=await submitVerifiedOwnerRunpod(config,input);
    assert.equal(duplicate.state,'not_sent');assert.equal(calls.filter(call=>call.method==='POST').length,1);
  } finally {f.sqlite.close();}
});

test('verified dispatcher refuses an excessive live quote before creating a provider job',async()=>{
  const f=await fixture();let posts=0;
  try {
    const config={...f.env,OWNER_RUNPOD_ENDPOINT_ID:f.input.endpointId,OWNER_RUNPOD_GPU_PROFILE:'T4',
      OWNER_RUNPOD_GPU_ID:'NVIDIA T4',OWNER_RUNPOD_GPU_POOL_ID:'T4_POOL',
      OWNER_RUNPOD_WORKER_IMAGE:'ghcr.io/unjuno/owner@sha256:'+'d'.repeat(64),RUNPOD_READ_API_KEY:'test-only-read-with-enough-characters',RUNPOD_OWNER_API_KEY:'test-secret-with-enough-characters'};
    const endpoint={id:f.input.endpointId,type:'QUEUE',image:config.OWNER_RUNPOD_WORKER_IMAGE,
      gpu:{count:1,pools:['T4_POOL']},workers:{min:0,max:1,idleTimeout:5,initTimeout:420},timeout:30000,
      ports:[],networkVolumes:[],mounts:{network:[],global:[],external:[]},args:'',env:{
        GPU_CONTROL_IMAGE_DIGEST:'sha256:'+'d'.repeat(64),GPU_CONTROL_OWNER_CALLBACKS_ENABLED:'true'}};
    const fetchImpl=async(url,init)=>{if(init.method==='POST') posts++;
      return new Response(JSON.stringify(url.endsWith('/v2/catalog/gpus')
        ? {gpus:[{id:'NVIDIA T4',pool:'T4_POOL',price:{serverless:0.5}}]} : endpoint));};
    const input={...f.input,fetchImpl,clock:()=>110000};delete input.endpointId;
    await assert.rejects(submitVerifiedOwnerRunpod(config,input),/OFFER_UNAVAILABLE/);
    assert.equal(posts,0);assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM owner_runpod_submissions').get().n,0);
  } finally {f.sqlite.close();}
});

test('cancelled, wrong endpoint and wrong credential do not submit',async()=>{
  const f=await fixture();let sends=0;const send=async()=>{sends++;return {id:'job_1234',status:'IN_QUEUE'};};
  try {
    const bad={...f.input.envelope,callback_key_b64:Buffer.alloc(32,9).toString('base64')};
    await assert.rejects(submitOwnerRunpodOnce(f.env,{...f.input,envelope:bad,send}),/SUBMISSION_INVALID/);
    assert.deepEqual(await submitOwnerRunpodOnce(f.env,{...f.input,endpointId:'endpoint_other',send}),{state:'not_sent'});
    f.sqlite.exec('UPDATE training_plans SET cancel_requested_at=109');
    await assert.rejects(submitOwnerRunpodOnce(f.env,{...f.input,send}),/SUBMISSION_INVALID/);
    assert.equal(sends,0);
  } finally {f.sqlite.close();}
});

test('a short remaining claim window cannot strand a paid job during startup',async()=>{
  const f=await fixture();
  let sends=0;
  try {
    const now=f.input.envelope.plan.expires_at-420;
    const result=await submitOwnerRunpodOnce(f.env,{...f.input,now,send:async()=>{sends++;}});
    assert.equal(result.state,'not_sent');
    assert.equal(sends,0);
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM owner_runpod_submissions').get().n,0);
  } finally {f.sqlite.close();}
});

test('the final fence checks the saved plan against the live cap before any provider POST',async()=>{
  const f=await fixture();
  try {
    const send=async()=>assert.fail('unfunded request');
    const record=JSON.parse(f.env.OWNER_RUNPOD_COST_EVIDENCE);
    for(const evidence of [undefined,'invalid',JSON.stringify({...record,automatic_retries:null}),
      JSON.stringify({...record,storage_microusd:9999}),JSON.stringify({...record,auto_top_up:true}),
      JSON.stringify({...record,evidence_sha256:'0'.repeat(64)})]){
      const env={...f.env,OWNER_RUNPOD_COST_EVIDENCE:evidence};
      assert.deepEqual(await submitOwnerRunpodOnce(env,{...f.input,send}),{state:'not_sent'});
    }
    assert.deepEqual(await submitOwnerRunpodOnce(f.env,{...f.input,clock:()=>201000,send}),{state:'not_sent'});
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM owner_runpod_submissions').get().n,0);
  } finally {f.sqlite.close();}
});

test('a standalone estimate requires verified support on the precise RunPod worker image',async()=>{
  const {plan,input:{now}}=await fixture();
  const env=bindFixture(plan,now);
  assert.ok(ownerRunpodFunding(env,plan,now));
  const standalone={...plan,manifest:evaluationManifest('runpod_gpu','experiment.py'),
    experiment_overlay:{lock_text:NO_WHEELS}};
  assert.equal(ownerRunpodFunding(env,standalone,now),null);
  for (const digest of ['sha256:'+'b'.repeat(64),plan.image_digest]) {
    env.OWNER_RUNPOD_COST_EVIDENCE=reviewedBound(plan,now,{standalone_cuda_worker_digest:digest});
    assert.equal(Boolean(ownerRunpodFunding(env,standalone,now)),digest===plan.image_digest);
  }
  env.OWNER_RUNPOD_COST_EVIDENCE=reviewedBound(plan,now,{
    standalone_cuda_worker_digest:plan.image_digest,automatic_retries:1});
  assert.equal(ownerRunpodFunding(env,standalone,now),null);
});

test('legacy approvals cannot inherit a larger transfer and changing the worker invalidates new approvals',async()=>{
  const f=await fixture({large:true,externalStaging:true});
  try {
    const {env,plan,input:{now}}=f;
    assert.equal(plan.funding.wheelhouse_limit_bytes,4294967296);
    assert.equal(matchesRunpodFunding(env,plan,now),true);
    for(const change of [{}, {wheelhouse_limit_bytes:4294967296},
        {large_input_worker_digest:plan.image_digest},
        {large_input_worker_digest:plan.image_digest,wheelhouse_limit_bytes:4294967297},
        {large_input_worker_digest:'sha256:'+'e'.repeat(64),wheelhouse_limit_bytes:4294967296},
        {large_input_worker_digest:plan.image_digest,wheelhouse_limit_bytes:4294967296,automatic_retries:1}]) {
      env.OWNER_RUNPOD_COST_EVIDENCE=reviewedBound(plan,now,change);
      assert.equal(matchesRunpodFunding(env,plan,now),false);
      if (Object.keys(change).length) assert.equal(ownerRunpodFunding(env,plan,now),null);
    }
  } finally {f.sqlite.close();}
});
