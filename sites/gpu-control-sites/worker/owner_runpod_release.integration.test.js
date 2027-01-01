import {runpodComputeStopped,runpodDispatchInventoryClear} from './owner_runpod_workers.js';
import assert from 'node:assert/strict';
import test from 'node:test';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync,readdirSync} from 'node:fs';
import {sha256Hex} from './sha256.js';
import {persistOwnerRunpodResult} from './owner_runpod_result.js';
import {NO_WHEELS,evaluationManifest} from './standalone_evaluation.js';
import {reconcileOwnerRunpodRelease} from './owner_runpod_release.js';
import {listTrainingSources} from './training_source.js';
import {listExperiments} from './experiment_list.js';
import {trainingPlanState} from './training_plan_state.js';
import {handleTrainingTool} from './training_tools.js';
import {readOwnerRunpodWorkers} from './owner_runpod_workers.js';
import {verifyOwnerRunpodEndpointAccess} from './owner_runpod_status_transport.js';

const blank={total:0,running:0,idle:0,initializing:0,throttled:0,unhealthy:0};
const endpoint='endpoint_test',jobId='owner_job_001',owner='owner',runId='a'.repeat(32);
const readKey='fixture-read-'.padEnd(32,'X'),ownerKey='fixture-owner-'.padEnd(32,'Z');
const config={OWNER_RUNPOD_ENDPOINT_ID:endpoint,RUNPOD_READ_API_KEY:readKey,RUNPOD_OWNER_API_KEY:ownerKey,
  OWNER_RUNPOD_STATUS_ENABLED:'true',OWNER_RUNPOD_RESULT_READ_ENABLED:'true',OWNER_RUNPOD_CANCEL_ENABLED:'true'};

async function fixture(terminal='COMPLETED',{large=false,checkpoint=true,save=true,prepaid=false,tensor=false}={}) {
  const raw=new DatabaseSync(':memory:');
  raw.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,
    expires_at INTEGER,cancelled_at INTEGER,dispatch_claimed_at INTEGER,dispatch_rejection TEXT,
    cleanup_confirmed_at INTEGER,provider_result_json TEXT,provider_observation_json TEXT,cancel_requested_at INTEGER);
    CREATE TABLE training_authorizations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,authorization_id TEXT,
    authorization_source TEXT,authorization_reference TEXT,decision_record_id TEXT,authorized_by TEXT,
    control_plane_sha TEXT,target_repository TEXT,target_sha TEXT,image_digest TEXT,provider TEXT,
    provider_resource_id TEXT,gpu_count INTEGER,runtime_seconds INTEGER,max_cost_microusd INTEGER,
    authorized_at INTEGER,expires_at INTEGER,consumed_at INTEGER);`);
  const dir=new URL('../drizzle/',import.meta.url);
  for (const name of readdirSync(dir).filter(n=>/^00(6[789]|7[0-7]|84)_owner_runpod_/.test(n)).sort())
    raw.exec(readFileSync(new URL(name,dir),'utf8'));
  const DB={prepare(sql){return {bind(...args){return {async first(){return raw.prepare(sql).get(...args)||null;},
    async all(){return {results:raw.prepare(sql).all(...args)};},
    async run(){return {meta:{changes:raw.prepare(sql).run(...args).changes}};}};}};}};
  const worker='b'.repeat(64),digest='sha256:'+'d'.repeat(64),commit='f'.repeat(40),binding=await sha256Hex(owner);
  const plan={provider:'runpod_gpu',provider_resource_id:endpoint,execution_kind:'owner_selected_python',
    repository:'owner/repo',commit,image_digest:digest,provider_charge_hard_capped:true,release_bound:true,
    funding:{automatic_retries:0,...(large?{wheelhouse_limit_bytes:4294967296,large_input_worker_digest:digest}:{})},
    manifest:{task:'evaluate',outputs:checkpoint?['metrics.json','checkpoints']:['metrics.json']}};
  if (tensor) Object.assign(plan,{manifest:evaluationManifest('runpod_gpu','src/model_tensor.py','A40'),
    experiment_overlay:{lock_text:NO_WHEELS},lock_sha256:await sha256Hex(NO_WHEELS)});
  if (prepaid) Object.assign(plan,{paid:true,paid_fallback_allowed:false,price_source:'operator_configured_maximum',
    provider_charge_hard_capped:false,max_cost_microusd:1000000,estimated_staging_cost_microusd:100000,
    funding:{scope:'prepaid_account_once_v1',evidence_sha256:'9'.repeat(64),automatic_retries:'provider_managed',
      application_resubmissions:0,auto_top_up:false,overage_allowed:false,additional_charge_cap_microusd:0,
      maximum_prepaid_exposure_microusd:15000000,compute_reservation_microusd:1000000,staging_microusd:100000}});
  const json=JSON.stringify(plan),fp=await sha256Hex(JSON.stringify([owner,json]));
  raw.prepare('INSERT INTO training_plans VALUES(?,?,?,?,1000,NULL,10,NULL,NULL,NULL,NULL,?)')
    .run(runId,owner,fp,json,terminal==='CANCELLED'?22:null);
  raw.prepare(`INSERT INTO training_authorizations(plan_id,owner_id,fingerprint,authorized_by,authorized_at,expires_at,
    consumed_at,provider,provider_resource_id,target_repository,target_sha,image_digest)
    VALUES(?,?,?,?,9,50,10,'runpod_gpu',?,'owner/repo',?,?)`).run(runId,owner,fp,owner,endpoint,commit,digest);
  raw.prepare('INSERT INTO owner_runpod_execution_claims VALUES(?,?,?,?,?,14,?)')
    .run(runId,owner,fp,worker,binding,null);
  raw.prepare("INSERT INTO owner_runpod_source_stages VALUES(?,?,?,?,'sb-source0001','{}',11)").run(runId,owner,fp,commit);
  raw.prepare("INSERT INTO owner_runpod_input_descriptions VALUES(?,?,?,'sb-source0001','{}','described','{}','sb-describe01',12,13)")
    .run(runId,owner,fp);
  raw.prepare("INSERT INTO owner_runpod_upload_stages VALUES(?,?,?,'uploaded','{}',?,'sb-upload0001',14,18)")
    .run(runId,owner,fp,worker);
  raw.prepare("INSERT INTO owner_runpod_submissions VALUES(?,?,?,?,?,'accepted',?,20)").run(runId,owner,fp,worker,endpoint,jobId);
  const inputs=new Map(),outputs=new Map(),artifacts=[],deleted=[],calls=[];
  for (const [kind,sha] of [['source','1'.repeat(64)],['wheelhouse','2'.repeat(64)]]) {
    raw.prepare(`INSERT INTO owner_runpod_inputs${large?'_v2':''} VALUES(?,?,?,?,?,?,10,'ready',15)`)
      .run(runId,owner,fp,worker,kind,sha);
    inputs.set(`runpod/inputs/${runId}/${worker}/${kind}/${sha}`,
      {size:10,customMetadata:{run_id:runId,worker_fingerprint:worker,kind,sha256:sha}});
  }
  if (terminal!=='CANCELLED') raw.exec('UPDATE owner_runpod_execution_claims SET claimed_at=21');
  const env={...config,DB,BUCKET:{
    async head(k){return inputs.get(k)??null;},
    async delete(k){assert.ok(inputs.has(k));inputs.delete(k);deleted.push(k);},
    async get(k,{range}){const r=outputs.get(k);if (!r) return null;
      return {size:r.bytes.length,range,customMetadata:r.metadata,
        arrayBuffer:async()=>r.bytes.slice(range.offset,range.offset+range.length).buffer};}
  }};
  const job={id:jobId,status:terminal};
  if (terminal==='COMPLETED') {
    for(const [path,data] of [['metrics.json','{"loss":0.5}'],...(checkpoint?[['checkpoints/weights.pt','weights']]:[])]) {
      const bytes=new TextEncoder().encode(data),sha=await sha256Hex(bytes),id=await sha256Hex(path);
      raw.prepare("INSERT INTO owner_runpod_artifacts VALUES(?,?,?,?,?,?,?,'ready',22)").run(runId,owner,fp,id,path,sha,bytes.length);
      artifacts.push({artifact_id:id,path,sha256:sha,size_bytes:bytes.length});
      outputs.set(`runpod/runs/${runId}/${binding}/${id}/${sha}`,
        {bytes,metadata:{run_id:runId,owner_binding_sha256:binding,artifact_id:id,sha256:sha}});
    }
    job.output={state:'completed_gpu_unverified',run_id:runId,plan_fingerprint:worker,exit_code:0,
      gpu_used:null,cleanup:'unknown',artifacts,metrics:{loss:0.5},output:'not trusted',output_truncated:false,
      artifact_transport:'owner_store',worker_gpu_observation:'descendant_sm_sample'};
    if (tensor) {
      delete job.output.worker_gpu_observation;
      Object.assign(job.output,{output:'',synchronized_cuda_matmuls:2});
    }
    if (save) assert.equal(await persistOwnerRunpodResult(env,{owner,runId,planFingerprint:fp,job}),true);
  } else raw.prepare('UPDATE training_plans SET provider_observation_json=?')
    .run(JSON.stringify({state:'cleanup_pending',provider_terminal_state:terminal.toLowerCase(),observed_at:23}));
  const f={raw,env,job,inputs,outputs,deleted,calls,fp,now:100,fleet:{workers:[],summary:blank},active:0};
  f.fetchImpl=async (url,options)=>{
    calls.push(url);
    assert.equal(options.method,'GET');assert.equal(options.redirect,'manual');assert.equal(options.cache,'no-store');
    if (url===`https://api.runpod.io/v2/serverless/${endpoint}/workers`) {
      assert.equal(options.headers.authorization,'Bearer '+readKey);
      return Response.json(f.fleet);
    }
    assert.equal(options.headers.authorization,'Bearer '+ownerKey);
    if(url===`https://api.runpod.ai/v2/${endpoint}/health`)
      return Response.json({jobs:{inQueue:0,inProgress:f.active},workers:{running:0}});
    assert.equal(url,`https://api.runpod.ai/v2/${endpoint}/status/${jobId}`);
    return Response.json(f.job);
  };
  f.refresh=()=>reconcileOwnerRunpodRelease(f.env,{owner,runId,planFingerprint:fp,fetchImpl:f.fetchImpl,clock:()=>1000*f.now});
  f.row=()=>raw.prepare('SELECT * FROM training_plans').get();
  f.state=async()=>trainingPlanState(f.env,owner,runId);
  return f;
}

test('two independent idle snapshots release only the claimed run and preserve R2 results and GPU uncertainty',async()=>{
  for (const [large,prepaid] of [[false,false],[true,false],[false,true]]) {
    const f=await fixture('COMPLETED',{large,checkpoint:!large,prepaid});
    try {
      const saved=f.row().provider_result_json;
      assert.equal((await f.refresh()).next_check_at,106);
      assert.equal(f.deleted.length,0);assert.equal(f.row().cleanup_confirmed_at,null);
      f.now=105;
      assert.equal((await f.refresh()).next_check_at,106);assert.equal(f.calls.length,2);
      f.now=106;
      assert.deepEqual(await f.refresh(),{compute:'confirmed',inputs:'confirmed'});
      assert.equal(f.row().cleanup_confirmed_at,106);assert.equal(f.deleted.length,2);
      assert.equal(f.outputs.size,large?1:2);assert.equal(f.row().provider_result_json,saved);
      const state=await f.state();
      assert.equal(state.machine_state.state,'completed_gpu_unverified');
      assert.equal(state.machine_state.cleanup_state,'confirmed');
      assert.equal(state.machine_state.cleanup,'confirmed');
      assert.equal(state.machine_state.gpu_used,null);
      assert.equal(state.machine_state.worker_gpu_observation,'descendant_sm_sample');
      assert.equal(state.machine_state.final_cost_verified,false);
      assert.deepEqual(state.next_allowed_actions,large?['training_artifact']:['training_checkpoint','training_artifact']);
      assert.doesNotMatch(JSON.stringify(state),/owner_job_001|fixture-read|not trusted|runpod_release_binding/);
      await f.refresh();assert.equal(f.calls.length,4);assert.equal(f.deleted.length,2);
    } finally {f.raw.close();}
  }
});

test('failure, timeout and cancellation need an exact terminal job, worker release and both inputs gone',async()=>{
  for(const status of ['FAILED','TIMED_OUT','CANCELLED']) {
    const f=await fixture(status);
    try {
      f.job.status='IN_PROGRESS';
      assert.equal((await f.refresh()).compute,'unknown');assert.equal(f.row().provider_result_json,null);
      f.job.status=status;
      assert.equal((await f.refresh()).next_check_at,106);
      assert.equal(f.deleted.length,0);assert.equal(f.row().cleanup_confirmed_at,null);
      f.now=107;
      assert.equal((await f.refresh()).inputs,'confirmed');
      const state=await f.state();
      assert.equal(state.machine_state.state,status==='CANCELLED'?'cancelled':'failed');
      assert.equal(state.machine_state.provider_terminal_state,status.toLowerCase());
      assert.equal(state.machine_state.cleanup_state,'confirmed');
      assert.deepEqual(state.next_allowed_actions,[]);
      assert.equal(f.deleted.length,2);
    } finally {f.raw.close();}
  }
});

test('independent inventory distinguishes scaled down, busy, unhealthy and unreadable workers',async()=>{
  for(const key of ['idle','initializing','throttled','unhealthy','running']) {
    const fetchImpl=async url=>url.endsWith('/workers') ?
      Response.json({endpointVersion:4,workers:[{status:key.toUpperCase(),isStale:false,version:4,private:'redact'}],summary:{...blank,total:1,[key]:1}}) :
      Response.json({workers:{running:0},jobs:{inQueue:0,inProgress:0}});
    const data=await verifyOwnerRunpodEndpointAccess(config,{fetchImpl,observeWorkers:true,observeQueue:true});
    assert.equal(data.state,key==='running'?'busy':'empty');
    assert.equal(runpodComputeStopped(data),['idle','initializing','throttled'].includes(key));
    assert.equal(runpodDispatchInventoryClear(data),key==='idle');
    assert.deepEqual(data.worker_inventory,{state:key==='running'?'busy':'scaled_down',total:1,current_version:true,
      counts:{running:0,idle:0,initializing:0,throttled:0,unhealthy:0,[key]:1}});
    assert.doesNotMatch(JSON.stringify(data),/redact/);
  }
  for (const make of [
    ()=>Response.json({workers:[],summary:{}}),
    ()=>Response.json({workers:[{status:'RUNNING'}],summary:{...blank,total:1,idle:1}}),
    ()=>Response.json({workers:[{status:'UNRECOGNIZED'}],summary:{...blank,total:1,idle:1}}),
    ()=>Response.json({workers:[{}],summary:{...blank,total:1,idle:1}}),
    ()=>Response.json({workers:[],summary:{...blank,unhealthy:1}}),
    ()=>Response.json({workers:[{}],summary:blank}),()=>Response.json({workers:[],summary:{...blank,total:'0'}}),
    ()=>Response.json({workers:[],summary:blank,nextPageToken:'partial'}),
    ()=>Response.json({workers:[],summary:{...blank,unknown:1}}),
    ()=>Response.json({workers:[],summary:blank},{status:206}),
    ()=>new Response('sensitive error',{status:403}),()=>new Response('oversize'.repeat(18000)),
    ()=>Response.redirect('https://elsewhere.invalid'),()=>{throw Error('private detail');}
  ]) assert.deepEqual(await readOwnerRunpodWorkers(config,{fetchImpl:async()=>make()}),{state:'unknown'});
  assert.deepEqual(await readOwnerRunpodWorkers({...config,RUNPOD_READ_API_KEY:ownerKey},{
    fetchImpl:async()=>assert.fail('credentials may not be shared')}),{state:'unknown'});
});

test('busy and interrupted snapshots reset the idle interval, never the original send or budget',async()=>{
  for (const fault of ['worker','job','denied','timeout','stale']) {
    const f=await fixture();
    try {
      const fetch=f.fetchImpl;
      const submission=f.raw.prepare('SELECT * FROM owner_runpod_submissions').get();
      await f.refresh();
      f.now=107;
      if(fault==='job') f.active=1;
      if(fault==='worker') f.fleet={workers:[{status:'RUNNING'}],summary:{...blank,total:1,running:1}};
      if(fault==='denied') f.fetchImpl=async()=>new Response('no',{status:403});
      if(fault==='timeout') f.fetchImpl=async()=>{throw Error('timeout');};
      if(fault==='stale') f.now=410;
      assert.equal((await f.refresh()).compute,'unknown');
      assert.equal(f.deleted.length,0);assert.equal(f.row().cleanup_confirmed_at,null);
      f.active=0;f.fleet={workers:[],summary:blank};f.fetchImpl=fetch;
      if(fault!=='stale') {
        f.now+=7;assert.equal((await f.refresh()).compute,'unknown');
      }
      f.now+=7;assert.equal((await f.refresh()).compute,'confirmed');
      assert.deepEqual(f.raw.prepare('SELECT * FROM owner_runpod_submissions').get(),submission);
    } finally {f.raw.close();}
  }
});

test('lost input deletion response is recovered with the same proof, without rechecking an expired job',async()=>{
  const f=await fixture();
  try {
    const del=f.env.BUCKET.delete;let lost=true;
    f.env.BUCKET.delete=async k=>{await del(k);if(lost){lost=false;throw Error('lost response');}};
    await f.refresh();f.now=110;
    assert.deepEqual(await f.refresh(),{compute:'confirmed',inputs:'pending',reason:'RUNPOD_INPUT_CLEANUP_PENDING'});
    assert.equal(f.row().cleanup_confirmed_at,null);
    assert.equal(f.deleted.length,1);
    const calls=f.calls.length;
    f.now=3600;
    assert.deepEqual(await f.refresh(),{compute:'confirmed',inputs:'confirmed'});
    assert.equal(f.calls.length,calls);assert.equal(f.deleted.length,2);
    assert.equal(f.outputs.size,2);
  } finally {f.raw.close();}
});

test('no provider access or cleanup on changed ownership, worker, endpoint, result or stopped-stage evidence',async()=>{
  const f=await fixture();
  try {
    for(const sql of [
      "UPDATE training_plans SET owner_id='other'",
      "UPDATE training_authorizations SET authorized_by='other'",
      "UPDATE training_authorizations SET consumed_at=NULL",
      "UPDATE training_authorizations SET target_repository='other/repo'",
      "UPDATE training_plans SET plan_json=json_set(plan_json,'$.commit','different')",
      "UPDATE training_plans SET provider_result_json=json_set(provider_result_json,'$.metrics.values.loss',19)",
      "UPDATE owner_runpod_submissions SET endpoint_id='elsewhere'",
      "UPDATE owner_runpod_submissions SET provider_job_id='job_other'",
      "UPDATE owner_runpod_submissions SET state='sending',provider_job_id=NULL",
      "UPDATE owner_runpod_execution_claims SET claimed_at=NULL",
      "UPDATE owner_runpod_execution_claims SET worker_fingerprint=lower(hex(randomblob(32)))",
      "UPDATE owner_runpod_source_stages SET sandbox_id='sb-incorrect'",
      "UPDATE owner_runpod_input_descriptions SET sandbox_id='sb-upload0001'",
      "UPDATE owner_runpod_upload_stages SET sandbox_id='not-a-sandbox'"
    ]) {
      f.raw.exec('SAVEPOINT wrong;'+sql);
      assert.equal((await f.refresh()).compute,'unknown',sql);
      assert.equal(f.calls.length,0,sql);assert.equal(f.deleted.length,0,sql);
      assert.equal(f.row().cleanup_confirmed_at,null);
      f.raw.exec('ROLLBACK TO wrong; RELEASE wrong');
    }
  } finally {f.raw.close();}
});

test('a legacy result needs a matching provider job and verified artifact bytes before recovery',async()=>{
  const f=await fixture();
  try {
    f.raw.exec('UPDATE training_plans SET provider_observation_json=NULL');
    const fetch=f.fetchImpl;
    f.fetchImpl=async()=>new Response(null,{status:404});
    assert.equal((await f.refresh()).compute,'unknown');
    f.fetchImpl=fetch;f.job.output.metrics.loss=17;
    assert.equal((await f.refresh()).compute,'unknown');
    assert.equal(f.deleted.length,0);
    f.job.output.metrics.loss=0.5;
    assert.equal((await f.refresh()).next_check_at,106);f.now=107;
    assert.equal((await f.refresh()).inputs,'confirmed');
  } finally {f.raw.close();}
});

test('an observation race or altered temporary object never releases the lease',async()=>{
  const f=await fixture();
  try {
    await f.refresh();f.now=110;
    const fetch=f.fetchImpl;
    f.fetchImpl=async (...args)=>{
      if(args[0].endsWith('/workers')) f.raw.exec("UPDATE owner_runpod_submissions SET provider_job_id='otherjob'");
      return fetch(...args);
    };
    assert.equal((await f.refresh()).compute,'unknown');
    assert.equal(f.row().cleanup_confirmed_at,null);assert.equal(f.deleted.length,0);
    f.fetchImpl=fetch;
    f.raw.prepare('UPDATE owner_runpod_submissions SET provider_job_id=?').run(jobId);
    for(const item of f.inputs.values()) item.customMetadata.run_id='other';
    assert.equal((await f.refresh()).inputs,'pending');
    assert.equal(f.deleted.length,0);assert.equal(f.row().cleanup_confirmed_at,null);
  } finally {f.raw.close();}
});

test('MCP status resumes from a persisted result, cancel cannot overwrite it, and completed reads make no provider calls',async()=>{
  const f=await fixture('COMPLETED',{save:false});
  const fetch=globalThis.fetch,clock=Date.now;
  try {
    globalThis.fetch=f.fetchImpl;Date.now=()=>f.now*1000;
    const call=name=>handleTrainingTool(name,{run_id:runId},{env:f.env,owner,
      isConfigured:()=>true,delegate:async()=>assert.fail('never delegate')});
    const saved=await call('training_status');
    assert.equal(saved.machine_state.state,'completed_gpu_unverified');
    assert.equal(saved.machine_state.cleanup_state,'unknown');
    assert.doesNotMatch(saved.human_summary,/CUDA行列積/);
    assert.match(saved.human_summary,/解放は未確認/);
    assert.equal((await call('training_cancel')).machine_state.cancel_requested_at,null);
    const first=await call('training_status');
    assert.equal(first.blocking_reason,'RUNPOD_IDLE_RECHECK');
    assert.equal(first.machine_state.next_check_at,106);
    assert.deepEqual(first.next_allowed_actions,['training_status','training_checkpoint','training_artifact']);
    f.now=107;
    const last=await call('training_status');
    assert.equal(last.machine_state.cleanup_state,'confirmed');
    assert.equal(last.machine_state.metrics.values.loss,0.5);
    assert.deepEqual(await call('training_status'),last);
    assert.equal(f.calls.filter(u=>u.includes('/status/')).length,1);
    assert.equal(f.calls.length,5);
    assert.equal(f.deleted.length,2);
  } finally {globalThis.fetch=fetch;Date.now=clock;f.raw.close();}
});

test('first tensor result reports the same CUDA evidence as later reads before cleanup',async()=>{
  const f=await fixture('COMPLETED',{save:false,tensor:true,checkpoint:false,prepaid:true});
  const fetch=globalThis.fetch,clock=Date.now;
  try {
    globalThis.fetch=f.fetchImpl;Date.now=()=>f.now*1000;
    const status=()=>handleTrainingTool('training_status',{run_id:runId},{env:f.env,owner,
      isConfigured:()=>true,delegate:async()=>assert.fail('no dispatch')});
    const result=await status();
    assert.equal(result.machine_state.state,'completed_gpu_unverified');
    assert.equal(result.machine_state.gpu_used,null);
    assert.deepEqual(result.machine_state.gpu_observation,
      {kind:'synchronized_cuda_matmuls',count:2,whole_workload_verified:false});
    assert.equal(result.machine_state.cleanup_state,'unknown');
    assert.match(result.human_summary,/CUDA行列積を2回/);
    assert.match(result.human_summary,/解放は未確認/);
    assert.equal(result.human_summary,(await f.state()).human_summary);
    assert.ok(result.next_allowed_actions.includes('training_status'));
    const idle=await status();
    assert.equal(idle.blocking_reason,'RUNPOD_IDLE_RECHECK');
    assert.match(idle.human_summary,/CUDA行列積を2回/);
    f.now=107;
    const released=await status();
    assert.equal(released.machine_state.cleanup_state,'confirmed');
    assert.match(released.human_summary,/CUDA行列積を2回/);
    assert.doesNotMatch(released.human_summary,/解放は未確認/);
    assert.deepEqual(released.next_allowed_actions,['training_artifact']);
    assert.equal(f.calls.filter(u=>u.includes('/status/')).length,1);
  } finally {globalThis.fetch=fetch;Date.now=clock;f.raw.close();}
});

test('saved outcome and compute release agree in both owner history APIs and individual status',async()=>{
  for(const [terminal,tensor] of [['COMPLETED',true],['COMPLETED'],['FAILED'],['TIMED_OUT'],['CANCELLED']]) {
    const f=await fixture(terminal,{tensor,checkpoint:!tensor});
    try {
      f.raw.exec(`ALTER TABLE training_plans ADD COLUMN registration_id TEXT DEFAULT 'registered';
        ALTER TABLE training_plans ADD COLUMN created_at INTEGER DEFAULT 5;
        CREATE TABLE training_registrations(id TEXT,owner_id TEXT,repository TEXT,source_sha TEXT,created_at INTEGER,execution_kind TEXT);
        INSERT INTO training_registrations SELECT 'registered',owner_id,'owner/repo',json_extract(plan_json,'$.commit'),1,'owner_selected_python' FROM training_plans;
        CREATE TABLE training_execution_specs(id TEXT,owner_id TEXT,registration_id TEXT,spec_json TEXT,created_at INTEGER);
        CREATE TABLE runs(id TEXT,owner_id TEXT,plan_id TEXT,state TEXT,created_at INTEGER,updated_at INTEGER,
          completed_at INTEGER,cleanup_state TEXT,result_json TEXT,result_artifact_id TEXT,lease_id TEXT,cleanup_receipt_json TEXT);
        CREATE TABLE plans(id TEXT,workload TEXT,repository TEXT,source_sha TEXT,image_digest TEXT,provider TEXT);
        CREATE TABLE gateway_delegated_plans(id TEXT,owner_id TEXT,state TEXT,cancelled_at INTEGER,
          submit_attempted_at INTEGER,provider_state TEXT,provider_response_json TEXT,terminal_at INTEGER,
          created_at INTEGER,updated_at INTEGER,workload TEXT,source_run_id TEXT,approved_plan_json TEXT,expires_at INTEGER);`);
      for(const when of [100,109]) {
        f.now=when;await f.refresh();
        const state=(await f.state()).machine_state;
        const a=(await listTrainingSources(f.env.DB,owner,f.env)).machine_state.runs;
        const b=(await listExperiments(f.env,owner,{provider:'runpod_gpu',state:state.state,limit:1})).experiments;
        assert.equal(a.length,1);assert.equal(b.length,1);
        if (state.failure_code) {
          for (const item of [a[0],b[0]]) {
            assert.equal(item.failure_code,state.failure_code);
            assert.equal(item.resubmit_allowed,false);
          }
        }
        for(const row of [a[0],b[0],state]) {
          if (tensor) {
            assert.deepEqual(row.gpu_observation,{kind:'synchronized_cuda_matmuls',count:2,whole_workload_verified:false});
            assert.equal(row.runpod_tensor_observation,undefined);
          }
          assert.equal(row.run_id,runId);
          assert.equal(row.provider_terminal_state,terminal.toLowerCase());
          assert.equal(row.cleanup_state,when===100?'unknown':'confirmed');
          assert.equal(row.state,terminal==='COMPLETED'?'completed_gpu_unverified':terminal==='CANCELLED'?'cancelled':'failed');
          assert.doesNotMatch(JSON.stringify(row),/runpod_terminal_binding|runpod_release_binding|owner_job_001/);
        }
      }
    } finally {f.raw.close();}
  }
});

test('two clients resuming the same idle observation cannot double-delete or replace the result',async()=>{
  const f=await fixture('COMPLETED');
  try {
    const result=f.row().provider_result_json;
    await Promise.all([f.refresh(),f.refresh()]);
    assert.equal(f.row().cleanup_confirmed_at,null);
    assert.equal(f.deleted.length,0);
    f.now=107;
    const responses=await Promise.all([f.refresh(),f.refresh()]);
    assert.equal(responses.filter(x=>x.inputs==='confirmed').length,1);
    assert.equal(f.row().cleanup_confirmed_at,f.now);
    assert.equal(f.deleted.length,2);
    assert.equal(new Set(f.deleted).size,2);
    assert.equal(f.row().provider_result_json,result);
    assert.equal((await f.state()).machine_state.cleanup_state,'confirmed');
  } finally {f.raw.close();}
});

test('status can release stopped workers without waiting for the inventory to disappear',async()=>{
  const f=await fixture('COMPLETED');
  const fetch=globalThis.fetch,clock=Date.now;
  try {
    globalThis.fetch=f.fetchImpl;Date.now=()=>f.now*1000;
    const call=async key=>{
      f.fleet={workers:[{id:'not-public',status:key.toUpperCase()}],summary:{...blank,total:1,[key]:1}};
      return handleTrainingTool('training_status',{run_id:runId},{env:f.env,owner,
        isConfigured:()=>true,delegate:async()=>assert.fail('do not delegate')});
    };
    for (const key of ['unhealthy','running']) {
      const blocked=await call(key);
      assert.equal(blocked.blocking_reason,'RUNPOD_RELEASE_UNVERIFIED');
      assert.equal(blocked.machine_state.owner_endpoint_queue.worker_inventory.counts[key],1);
      assert.equal(blocked.machine_state.cleanup_state,'unknown');
      assert.doesNotMatch(JSON.stringify(blocked),/not-public|解放済み/);
    }
    const observed=await call('throttled');
    assert.equal(observed.machine_state.state,'completed_gpu_unverified');
    assert.equal(observed.machine_state.cleanup_state,'unknown');
    assert.equal(observed.blocking_reason,'RUNPOD_IDLE_RECHECK');
    assert.equal(observed.machine_state.resubmit_allowed,false);
    assert.match(observed.human_summary,/稼働ワーカー数ゼロ/);
    assert.doesNotMatch(JSON.stringify(observed),/not-public|解放済み/);
    assert.equal(f.deleted.length,0);
    f.now=107;
    const last=await call('idle');
    assert.equal(last.machine_state.cleanup_state,'confirmed');
    assert.match(last.human_summary,/稼働ワーカーはゼロ/);
    assert.equal(f.deleted.length,2);
  } finally {globalThis.fetch=fetch;Date.now=clock;f.raw.close();}
});

test('matrix evidence must match the claimed standalone worker, never an arbitrary result or mixed signals',async()=>{
  for (const tensor of [true,false]) {
    const f=await fixture('COMPLETED',{save:false,tensor,checkpoint:false});
    const save=()=>persistOwnerRunpodResult(f.env,{owner,runId,planFingerprint:f.fp,job:f.job});
    try {
      const original={...f.job.output};
      for (const invalid of [{synchronized_cuda_matmuls:0},{synchronized_cuda_matmuls:2049},
        {synchronized_cuda_matmuls:true},{synchronized_cuda_matmuls:0.5},{output:'untrusted'},
        {worker_gpu_observation:'descendant_sm_sample'},{plan_fingerprint:'7'.repeat(64)}]) {
        f.job.output={...original,output:'',synchronized_cuda_matmuls:2,...invalid};
        await assert.rejects(save);
        assert.equal(f.row().provider_result_json,null);
      }
      if (!tensor) {
        delete f.job.output.worker_gpu_observation;
        f.job.output.plan_fingerprint=original.plan_fingerprint;
        await assert.rejects(save);
      }
      f.job.output=original;
      assert.equal(await save(),true);
    } finally {f.raw.close();}
  }
});

test('accepted completed transport with exact worker exception is failed and can release after idle',async()=>{
  const f=await fixture('COMPLETED',{save:false,prepaid:true});
  try {
    const out={state:'failed',reason:'OWNER_RUNPOD_EXECUTION_FAILED',gpu_used:null,cleanup:'unknown'};
    const save=()=>persistOwnerRunpodResult(f.env,{owner,runId,planFingerprint:f.fp,job:f.job});
    f.job.output=out;
    assert.equal(await save(),false);
    f.raw.exec('DELETE FROM owner_runpod_artifacts');
    f.job.output={...out,extra:'untrusted'};
    await assert.rejects(save);
    f.job.output=out;
    assert.equal(await save(),true);
    assert.equal((await f.state()).machine_state.state,'failed');
    assert.equal((await f.refresh()).next_check_at,106);
    assert.equal(f.deleted.length,0);
    f.now=107;
    assert.equal((await f.refresh()).inputs,'confirmed');
    assert.equal(f.deleted.length,2);
    const state=(await f.state()).machine_state;
    assert.equal(state.state,'failed');
    assert.equal(state.provider_terminal_state,'completed');
    assert.equal(state.cleanup_state,'confirmed');
  } finally {f.raw.close();}
});
