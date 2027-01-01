import { bindFixture } from '../prototypes/runpod_funding_fixture.js';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';
import { stageOwnerRunpodInput } from './owner_runpod_input_stage.js';
import { progressOwnerRunpodUpload } from './owner_runpod_upload.js';
import { submitUploadedOwnerRunpod } from './owner_runpod_submit_uploaded.js';

async function fixture(prepaid=false) {
  const raw=new DatabaseSync(':memory:');
  raw.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,expires_at INTEGER,
    dispatch_claimed_at INTEGER,cancelled_at INTEGER,cancel_requested_at INTEGER,dispatch_rejection TEXT,cleanup_confirmed_at INTEGER,
    provider_result_json TEXT,provider_observation_json TEXT);
    CREATE TABLE training_authorizations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,authorization_id TEXT,authorization_source TEXT,
      authorization_reference TEXT,decision_record_id TEXT,authorized_by TEXT,control_plane_sha TEXT,target_repository TEXT,target_sha TEXT,
      image_digest TEXT,provider TEXT,provider_resource_id TEXT,gpu_count INTEGER,runtime_seconds INTEGER,max_cost_microusd INTEGER,
      authorized_at INTEGER,expires_at INTEGER,consumed_at INTEGER);
    CREATE TABLE modal_compute_budget_reservations(run_id TEXT,source TEXT,plan_fingerprint TEXT,reserved_microusd INTEGER);
    CREATE TABLE owner_kaggle_status_limits(scope TEXT PRIMARY KEY,window_started_at INTEGER,last_checked_at INTEGER,call_count INTEGER);`);
  for(const file of ['0067_owner_runpod_execution_claims.sql','0068_owner_runpod_claim_credentials.sql','0070_owner_runpod_inputs.sql',
      '0072_owner_runpod_submissions.sql','0073_owner_runpod_submission_observation.sql','0074_owner_runpod_source_stages.sql',
      '0075_owner_runpod_input_descriptions.sql','0076_owner_runpod_upload_stages.sql'])
    raw.exec(readFileSync(new URL('../drizzle/'+file,import.meta.url),'utf8'));
  const owner='owner',runId='a'.repeat(32),now=1000,plan={provider:'runpod_gpu',execution_kind:'owner_selected_python',
    repository:'owner/model',commit:'b'.repeat(40),manifest_sha256:'c'.repeat(64),lock_sha256:'d'.repeat(64),
    dependencies_lock:'requirements.lock',command:['python','train.py'],estimated_staging_cost_microusd:556,
    staging_image_id:'im-12345678',staging_hourly_microusd:1000,staging_quote_expires_at:3000,staging_max_seconds:1800,
    gpu_profile:'T4',gpu_count:1,runtime_seconds:120,max_cost_microusd:10000,image_digest:'sha256:'+'9'.repeat(64),
    image:'example/owner@sha256:'+'9'.repeat(64),provider_resource_id:'endpoint_123',quote_expires_at:3000,
    configured_max_hourly_microusd:50000,paid:true,paid_fallback_allowed:false,provider_charge_hard_capped:false,
    estimated_billable_seconds:545,
    manifest:{schema_version:1,task:'train',python_version:'3.12',entrypoint:'train.py',dependencies_lock:'requirements.lock',
      outputs:['metrics.json','checkpoints'],gpu_profiles:['T4']}};
  const fundingEnv=bindFixture(plan,now,prepaid);
  const saved=JSON.stringify(plan),fp=await sha256Hex(JSON.stringify([owner,saved]));
  raw.prepare('INSERT INTO training_plans VALUES(?,?,?,?,?,?,?,?,?,?,?,?)').run(runId,owner,fp,saved,1200,900,null,null,null,null,null,null);
  raw.prepare(`INSERT INTO training_authorizations(plan_id,owner_id,fingerprint,authorized_by,authorization_source,
    authorization_id,authorization_reference,control_plane_sha,decision_record_id,authorized_at,expires_at,consumed_at)
    VALUES(?,?,?,?,?,?,?,?,?,?,?,?)`).run(runId,owner,fp,owner,'chatgpt_mcp_write_confirmation','a'.repeat(32),
      'b'.repeat(64),'c'.repeat(40),`training-plan:${runId}:${fp}`,890,1100,900);
  raw.prepare('INSERT INTO modal_compute_budget_reservations VALUES(?,?,?,?)').run(runId,'owner_selected_training',fp,556);
  const source=new TextEncoder().encode('source'),wheels=new TextEncoder().encode('wheels');
  const binding={commit:plan.commit,manifest_sha256:plan.manifest_sha256,lock_sha256:plan.lock_sha256,
    dependencies_lock:plan.dependencies_lock,entrypoint:'train.py',wheelhouse_sha256:'e'.repeat(64),wheelhouse_packages:1,wheelhouse_bytes:6};
  const metadata={repository:plan.repository,commit:plan.commit,manifest_sha256:plan.manifest_sha256,lock_sha256:plan.lock_sha256,
    wheelhouse_digest:binding.wheelhouse_sha256,source:{sha256:await sha256Hex(source),size_bytes:source.length},
    wheelhouse:{sha256:await sha256Hex(wheels),size_bytes:wheels.length}};
  raw.prepare('INSERT INTO owner_runpod_input_descriptions VALUES(?,?,?,?,?,?,?,?,?,?)').run(runId,owner,fp,'sb-source123',
    canonicalJson(binding),'described',canonicalJson(metadata),'sb-describe123',950,960);
  const DB={prepare(sql){return {bind(...values){return {async first(){return raw.prepare(sql).get(...values)||null;},
    async run(){const r=raw.prepare(sql).run(...values);return {meta:{changes:Number(r.changes)}};}};}};}};
  const env={...fundingEnv,DB,RUNPOD_STATE_KEY_B64:Buffer.alloc(32,8).toString('base64'),BUCKET:{async put(_key,body){return {size:body.length};}},
    OWNER_RUNPOD_ENDPOINT_ID:'endpoint_123',OWNER_RUNPOD_WORKER_IMAGE:plan.image,OWNER_RUNPOD_GPU_PROFILE:'T4',
    OWNER_RUNPOD_GPU_ID:'NVIDIA T4',OWNER_RUNPOD_GPU_POOL_ID:'T4_POOL',RUNPOD_READ_API_KEY:'test-only-read-with-enough-characters',RUNPOD_OWNER_API_KEY:'test-key-with-enough-characters'};
  return {raw,env,args:{owner,runId,planFingerprint:fp,now},metadata,source,wheels};
}

test('upload response loss recovers the same input transfer without a second creation',async()=>{
  const f=await fixture(),calls=[];let key;
  try {
    const delegate=async(_env,owner,tool,args)=>{
      calls.push(tool);
      if(tool==='training_submit') {
        key=args.runpod_stage_key_b64;
        const t=args.runpod_upload_ticket;
        for(const [kind,body] of [['source',f.source],['wheelhouse',f.wheels]]) {
          const item=f.metadata[kind];
          await stageOwnerRunpodInput(f.env,{owner,runId:f.args.runId,planFingerprint:f.args.planFingerprint,
            workerPlan:t.worker_plan,workerFingerprint:t.worker_fingerprint,ownerBindingSha256:t.worker_plan.owner_binding_sha256,
            kind,sha256:item.sha256,sizeBytes:item.size_bytes,body,now:f.args.now});
        }
        throw Error('lost response');
      }
      return {state:'staging',phase:'inputs_uploaded',input_metadata:{commit:f.metadata.commit,
        source_sha256:f.metadata.source.sha256,wheelhouse_sha256:f.metadata.wheelhouse.sha256},
        stage_stop:{sandbox_id:'sb-upload123',commit:f.metadata.commit,exit_code:0}};
    };
    assert.deepEqual(await progressOwnerRunpodUpload(f.env,{...f.args,delegate}),{state:'uncertain'});
    assert.ok(key && !JSON.stringify(f.raw.prepare('SELECT * FROM owner_runpod_upload_stages').get()).includes(key));
    assert.deepEqual(await progressOwnerRunpodUpload(f.env,{...f.args,delegate}),{state:'uploaded'});
    assert.deepEqual(await progressOwnerRunpodUpload(f.env,{...f.args,delegate}),{state:'uploaded'});
    assert.deepEqual(calls,['training_submit','training_status']);
    assert.equal(f.raw.prepare('SELECT count(*) n FROM owner_runpod_inputs WHERE state=\'ready\'').get().n,2);
    let posts=0;
    const fetchImpl=async(url,init)=>{
      if(String(url).endsWith('/workers')) return Response.json({workers:[],summary:{total:0,running:0,idle:0,initializing:0,throttled:0,unhealthy:0}});
      if(url.endsWith('/health')) return Response.json({jobs:{inQueue:0,inProgress:0},workers:{running:0}});
      if(url.endsWith('/v2/catalog/gpus')) return new Response(JSON.stringify({gpus:[{id:'NVIDIA T4',pool:'T4_POOL',price:{serverless:0.04}}]}));
      if(url.includes('/v2/serverless/')) return new Response(JSON.stringify({id:'endpoint_123',type:'QUEUE',
        image:f.env.OWNER_RUNPOD_WORKER_IMAGE,gpu:{count:1,pools:['T4_POOL']},workers:{min:0,max:1,idleTimeout:5,initTimeout:420},
        timeout:30000,ports:[],networkVolumes:[],mounts:{network:[],global:[],external:[]},args:'',
        env:{GPU_CONTROL_IMAGE_DIGEST:'sha256:'+'9'.repeat(64),GPU_CONTROL_OWNER_CALLBACKS_ENABLED:'true'}}));
      assert.equal(init.method,'POST');posts++;
      const body=JSON.parse(init.body);assert.equal(body.input.plan.run_id,f.args.runId);
      assert.equal(body.input.callback_key_b64,key);
      return new Response(JSON.stringify({id:'job_1234',status:'IN_QUEUE'}));
    };
    const submit={...f.args,fetchImpl,clock:()=>1000000};
    assert.deepEqual(await submitUploadedOwnerRunpod(f.env,submit),{state:'accepted'});
    assert.deepEqual(await submitUploadedOwnerRunpod(f.env,submit),{state:'accepted'});
    assert.equal(posts,1);
    assert.equal(JSON.stringify(f.raw.prepare('SELECT * FROM owner_runpod_submissions').get()).includes(key),false);
  } finally {f.raw.close();}
});

test('upload cannot be marked complete without both matching stored inputs',async()=>{
  const f=await fixture();
  try {
    let calls=0;
    const delegate=async(_env,_owner,tool)=>{calls++;return tool==='training_submit'?{state:'preparing'}:
      {state:'staging',phase:'inputs_uploaded',input_metadata:{commit:f.metadata.commit,source_sha256:f.metadata.source.sha256,
        wheelhouse_sha256:f.metadata.wheelhouse.sha256},stage_stop:{sandbox_id:'sb-upload123',commit:f.metadata.commit,exit_code:0}};};
    assert.equal((await progressOwnerRunpodUpload(f.env,{...f.args,delegate})).state,'uploading');
    assert.equal((await progressOwnerRunpodUpload(f.env,{...f.args,delegate})).state,'uncertain');
    assert.equal(f.raw.prepare('SELECT state FROM owner_runpod_upload_stages').get().state,'bound');assert.equal(calls,2);
    assert.deepEqual(await submitUploadedOwnerRunpod(f.env,{...f.args,clock:()=>1000000,
      fetchImpl:async()=>assert.fail('GPU provider must not be called')}),{state:'unavailable'});
  } finally {f.raw.close();}
});

for (const prepaid of [false,true]) test('a lost GPU submission response is not sent a second time (prepaid='+prepaid+')',async()=>{
  const f=await fixture(prepaid);let posts=0;
  try {
    const delegate=async(_env,owner,tool,args)=>{
      if(tool==='training_submit') {
        const t=args.runpod_upload_ticket;
        for(const [kind,body] of [['source',f.source],['wheelhouse',f.wheels]]) {
          const item=f.metadata[kind];
          await stageOwnerRunpodInput(f.env,{owner,runId:f.args.runId,planFingerprint:f.args.planFingerprint,
            workerPlan:t.worker_plan,workerFingerprint:t.worker_fingerprint,ownerBindingSha256:t.worker_plan.owner_binding_sha256,
            kind,sha256:item.sha256,sizeBytes:item.size_bytes,body,now:f.args.now});
        }
        return {state:'preparing'};
      }
      return {state:'staging',phase:'inputs_uploaded',input_metadata:{commit:f.metadata.commit,
        source_sha256:f.metadata.source.sha256,wheelhouse_sha256:f.metadata.wheelhouse.sha256},
        stage_stop:{sandbox_id:'sb-upload123',commit:f.metadata.commit,exit_code:0}};
    };
    assert.equal((await progressOwnerRunpodUpload(f.env,{...f.args,delegate})).state,'uploading');
    assert.equal((await progressOwnerRunpodUpload(f.env,{...f.args,delegate})).state,'uploaded');
    const fetchImpl=async(url)=>{
      if(String(url).endsWith('/workers')) return Response.json({workers:[],summary:{total:0,running:0,idle:0,initializing:0,throttled:0,unhealthy:0}});
      if(url.endsWith('/health')) return Response.json({jobs:{inQueue:0,inProgress:0},workers:{running:0}});
      if(url.endsWith('/v2/catalog/gpus')) return new Response(JSON.stringify({gpus:[{id:'NVIDIA T4',pool:'T4_POOL',price:{serverless:0.04}}]}));
      if(url.includes('/v2/serverless/')) return new Response(JSON.stringify({id:'endpoint_123',type:'QUEUE',
        image:f.env.OWNER_RUNPOD_WORKER_IMAGE,gpu:{count:1,pools:['T4_POOL']},workers:{min:0,max:1,idleTimeout:5,initTimeout:420},
        timeout:30000,ports:[],networkVolumes:[],mounts:{network:[],global:[],external:[]},args:'',
        env:{GPU_CONTROL_IMAGE_DIGEST:'sha256:'+'9'.repeat(64),GPU_CONTROL_OWNER_CALLBACKS_ENABLED:'true'}}));
      posts++;throw Error('lost response');
    };
    const submit={...f.args,fetchImpl,clock:()=>1000000};
    assert.deepEqual(await submitUploadedOwnerRunpod(f.env,submit),{state:'uncertain'});
    assert.deepEqual(await submitUploadedOwnerRunpod(f.env,submit),{state:'uncertain'});
    assert.equal(posts,1);
    assert.equal(f.raw.prepare('SELECT state FROM owner_runpod_submissions').get().state,'sending');
  } finally {f.raw.close();}
});

test('the already-authorized upload can start after plan expiry within the fixed preparation window',async()=>{
  const f=await fixture();let calls=0;
  try {
    const delegate=async(_env,_owner,tool,args)=>{calls++;assert.equal(tool,'training_submit');
      assert.equal(args.authorization_dispatch_at,900);assert.equal(args.runpod_upload_ticket.worker_plan.expires_at,2700);
      return {state:'preparing'};};
    assert.deepEqual(await progressOwnerRunpodUpload(f.env,{...f.args,now:1250,delegate}),{state:'uploading'});
    assert.equal(calls,1);
  } finally {f.raw.close();}
});

for (const prepaid of [false,true]) test('an already-authorized run can submit once after plan expiry if current price and inputs remain valid (prepaid='+prepaid+')',async()=>{
  const f=await fixture(prepaid);let posts=0;
  try {
    const now=1250;
    const delegate=async(_env,owner,tool,args)=>{
      if(tool==='training_submit') {
        const t=args.runpod_upload_ticket;
        for(const [kind,body] of [['source',f.source],['wheelhouse',f.wheels]]) {
          const item=f.metadata[kind];
          await stageOwnerRunpodInput(f.env,{owner,runId:f.args.runId,planFingerprint:f.args.planFingerprint,
            workerPlan:t.worker_plan,workerFingerprint:t.worker_fingerprint,ownerBindingSha256:t.worker_plan.owner_binding_sha256,
            kind,sha256:item.sha256,sizeBytes:item.size_bytes,body,now});
        }
        return {state:'preparing'};
      }
      return {state:'staging',phase:'inputs_uploaded',input_metadata:{commit:f.metadata.commit,
        source_sha256:f.metadata.source.sha256,wheelhouse_sha256:f.metadata.wheelhouse.sha256},
        stage_stop:{sandbox_id:'sb-upload123',commit:f.metadata.commit,exit_code:0}};
    };
    assert.equal((await progressOwnerRunpodUpload(f.env,{...f.args,now,delegate})).state,'uploading');
    assert.equal((await progressOwnerRunpodUpload(f.env,{...f.args,now,delegate})).state,'uploaded');
    const fetchImpl=async(url)=>{
      if(String(url).endsWith('/workers')) return Response.json({workers:[],summary:{total:0,running:0,idle:0,initializing:0,throttled:0,unhealthy:0}});
      if(url.endsWith('/health')) return Response.json({jobs:{inQueue:0,inProgress:0},workers:{running:0}});
      if(url.endsWith('/v2/catalog/gpus')) return new Response(JSON.stringify({gpus:[{id:'NVIDIA T4',pool:'T4_POOL',price:{serverless:0.04}}]}));
      if(url.includes('/v2/serverless/')) return new Response(JSON.stringify({id:'endpoint_123',type:'QUEUE',
        image:f.env.OWNER_RUNPOD_WORKER_IMAGE,gpu:{count:1,pools:['T4_POOL']},workers:{min:0,max:1,idleTimeout:5,initTimeout:420},
        timeout:30000,ports:[],networkVolumes:[],mounts:{network:[],global:[],external:[]},args:'',
        env:{GPU_CONTROL_IMAGE_DIGEST:'sha256:'+'9'.repeat(64),GPU_CONTROL_OWNER_CALLBACKS_ENABLED:'true'}}));
      posts++;return new Response(JSON.stringify({id:'job_1234',status:'IN_QUEUE'}));
    };
    const submit={...f.args,now,fetchImpl,clock:()=>now*1000};
    assert.deepEqual(await submitUploadedOwnerRunpod(f.env,submit),{state:'accepted'});
    assert.deepEqual(await submitUploadedOwnerRunpod(f.env,submit),{state:'accepted'});assert.equal(posts,1);
  } finally {f.raw.close();}
});
