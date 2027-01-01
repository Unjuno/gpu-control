import {evaluationManifest,NO_WHEELS} from './standalone_evaluation.js';
import {kagglePlanGate,independentKaggleHint} from './kaggle_isolation.js';
import {reviewedBound,prepaidFixture} from '../prototypes/runpod_funding_fixture.js';
import assert from 'node:assert/strict';
import { createHmac, createHash } from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { claimOwnerHfExecution } from './owner_hf_execution_context.js';
import { claimTrainingDispatch, findTrainingLeaseHolder } from './training_dispatch_claim.js';
import { authorizeTrainingMcpSubmit, getTrainingAuthorization } from './training_authorization.js';
import { submitTrainingPlan } from './training_submit.js';
import { prepareTrainingPlan } from './training_prepare.js';
import { previewTrainingPlan } from './training_preview.js';
import { trainingPlanState, persistTrainingTerminalResult } from './training_plan_state.js';
import { handleTrainingTool } from './training_tools.js';
import { sha256Hex } from './sha256.js';
import { canonicalJson } from './canonical_json.js';
import { validTrainingToolArguments } from './training_input_contract.js';
import { dispatchMcpTool } from './mcp_tool_dispatch.js';
import { pendingKaggleSend } from './kaggle_isolation.js';
import {buildOwnerRunpodDraft} from './owner_runpod_plan.js';

async function fixture({ task = 'train' } = {}) {
  const sql = new DatabaseSync(':memory:');
  sql.exec(`CREATE TABLE training_registrations(id TEXT PRIMARY KEY,owner_id TEXT,repository TEXT,source_sha TEXT,execution_kind TEXT, created_at INTEGER DEFAULT 0);
    CREATE TABLE training_execution_specs(id TEXT PRIMARY KEY,owner_id TEXT,registration_id TEXT,spec_json TEXT,created_at INTEGER);
    CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,expires_at INTEGER,
      registration_id TEXT,idempotency_key TEXT,created_at INTEGER,
      cancelled_at INTEGER,dispatch_claimed_at INTEGER,dispatch_rejection TEXT,cleanup_confirmed_at INTEGER,
      cancel_requested_at INTEGER,provider_result_json TEXT,provider_observation_json TEXT,UNIQUE(owner_id,idempotency_key));
    CREATE TABLE training_authorizations(plan_id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,control_plane_sha TEXT,
      challenge_hash TEXT,expires_at INTEGER,authorized_at INTEGER,authorization_id TEXT,authorization_source TEXT,
      authorization_reference TEXT,decision_record_id TEXT,authorized_by TEXT,target_repository TEXT,target_sha TEXT,
      image_digest TEXT,provider TEXT,provider_resource_id TEXT,gpu_count INTEGER,runtime_seconds INTEGER,
      max_cost_microusd INTEGER,consumed_at INTEGER);
    CREATE TABLE provider_budget_policies(provider TEXT,monthly_limit_microusd INTEGER,per_run_limit_microusd INTEGER);
    INSERT INTO provider_budget_policies VALUES('runpod_gpu',NULL,1000000);
    CREATE TABLE provider_budget_reservations(run_id TEXT,provider TEXT,period_key TEXT,reserved_microusd INTEGER);
    CREATE TABLE provider_free_policies(provider TEXT,max_cost_microusd INTEGER,paid_fallback_allowed INTEGER);
    INSERT INTO provider_free_policies VALUES('kaggle',0,0),('huggingface_space',0,0);
    CREATE TABLE modal_compute_budget_policy(scope TEXT,per_run_limit_microusd INTEGER,monthly_limit_microusd INTEGER);
    INSERT INTO modal_compute_budget_policy VALUES('workspace',1000000,30000000);
    CREATE TABLE modal_gpu_admission_policy(scope TEXT,admission_enabled INTEGER);
    INSERT INTO modal_gpu_admission_policy VALUES('workspace',0);
    CREATE TABLE modal_compute_budget_reservations(run_id TEXT PRIMARY KEY,source TEXT,plan_fingerprint TEXT,
      period_key TEXT,reserved_microusd INTEGER,created_at INTEGER);
    CREATE TABLE owner_kaggle_status_limits(scope TEXT PRIMARY KEY,window_started_at INTEGER,last_checked_at INTEGER,call_count INTEGER);
    CREATE TABLE owner_hf_quota_limits(scope TEXT PRIMARY KEY,window_started_at INTEGER,last_checked_at INTEGER,call_count INTEGER);
    CREATE TABLE owner_kaggle_kernel_observations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,binding_sha256 TEXT,provider_version INTEGER,provider_state TEXT,observed_at INTEGER);
    CREATE TABLE owner_provider_operation_claims(plan_id TEXT,owner_id TEXT,fingerprint TEXT,operation TEXT,state TEXT,provider_version INTEGER);`);
  const db = { prepare(query) { return { bind(...params) { return { query, params,
    async first() { return sql.prepare(query).get(...params) || null; },
    async all() { return { results: sql.prepare(query).all(...params) }; },
    async run() { const value = sql.prepare(query).run(...params); return { meta: { changes: Number(value.changes) } }; },
  }; }, async first() { return sql.prepare(query).get() || null; },
  async all() { return { results: sql.prepare(query).all() }; } }; },
    async batch(statements) { sql.exec('BEGIN'); try {
      const results = statements.map(({query,params}) => {
        const statement = sql.prepare(query);
        if (query.includes('RETURNING')) { const rows = statement.all(...params); return { results: rows, meta: { changes: rows.length } }; }
        const r = statement.run(...params); return { results: [], meta: { changes: Number(r.changes) } };
      }); sql.exec('COMMIT'); return results;
    } catch (error) { sql.exec('ROLLBACK'); throw error; } },
  };
  const now = Math.floor(Date.now() / 1000), owner='owner', runId='a'.repeat(32), registration='b'.repeat(32), commit='c'.repeat(40);
  const manifest = { schema_version:1, task, entrypoint:'train.py', python_version:'3.12',
    dependencies_lock:'requirements.lock', gpu_profiles:['T4'], outputs:['checkpoints','metrics.json'] };
  const manifestBytes=Buffer.from(JSON.stringify(manifest)), lockBytes=Buffer.from(`torch==2.0.0 --hash=sha256:${'d'.repeat(64)}\n`);
  const manifestSha=createHash('sha256').update(manifestBytes).digest('hex'), lockSha=createHash('sha256').update(lockBytes).digest('hex');
  const spec=(await sha256Hex(`${registration}:${manifestSha}:${lockSha}`)).slice(0,32);
  const stageImage='im-StageImage12345', control='e'.repeat(40), expires=now+500;
  const plan={execution_kind:'owner_selected_python',provider:'kaggle',registration_id:registration,execution_spec_id:spec,
    repository:'owner/project',commit,control_plane_sha:control,manifest,manifest_sha256:manifestSha,lock_sha256:lockSha,
    dependencies_lock:'requirements.lock',command:['python','train.py'],image_digest:stageImage,
    kaggle_owner:'example',accelerator:'NvidiaTeslaT4',provider_resource_id:'gpu-control-provider-adapter/owner_kaggle_stage',
    gpu_count:1,runtime_seconds:300,provider_max_cost_microusd:0,paid_fallback_allowed:false,
    max_cost_microusd:100000,staging_max_cost_microusd:100000,staging_runtime_seconds:600,staging_cpu_cores:1,
    staging_memory_mib:1024,staging_hourly_microusd:360000,estimated_staging_cost_microusd:Math.ceil(360000*600/3240),
    dataset_upload_runtime_seconds:60,kernel_push_runtime_seconds:60,estimated_total_sandbox_cost_microusd:Math.ceil(360000*720/3240),
    monthly_budget_microusd:30000000,quote_expires_at:expires};
  const text=JSON.stringify(plan), fingerprint=await sha256Hex(JSON.stringify([owner,text]));
  sql.prepare('INSERT INTO training_registrations(id,owner_id,repository,source_sha,execution_kind) VALUES(?,?,?,?,?)').run(registration,owner,plan.repository,commit,plan.execution_kind);
  sql.prepare('INSERT INTO training_plans(id,owner_id,fingerprint,plan_json,expires_at) VALUES(?,?,?,?,?)').run(runId,owner,fingerprint,text,expires);
  const env={DB:db,OWNER_KAGGLE_RELEASE_ENABLED:'true',OWNER_KAGGLE_ADMISSION_ENABLED:'true',OWNER_KAGGLE_DATASET_ADMISSION_ENABLED:'true',
    OWNER_KAGGLE_KERNEL_ADMISSION_ENABLED:'true',OWNER_KAGGLE_OUTPUT_READ_ENABLED:'true',OWNER_KAGGLE_STAGE_IMAGE_ID:stageImage,
    OWNER_TRAINING_STAGING_HOURLY_MICROUSD:'360000',OWNER_TRAINING_QUOTE_EXPIRES_AT:String(expires),
    OWNER_TRAINING_MONTHLY_MICROUSD:'30000000',MAP_TRAINING_CONTROL_PLANE_SHA:control,
    OWNER_TRAINING_MAX_COST_MICROUSD:'100000',OWNER_KAGGLE_ACCOUNT:'example'};
  const oldFetch=globalThis.fetch;
  globalThis.fetch=async (url,options)=>{
    if (options?.method === 'HEAD') return new Response(null,{status:new URL(url).pathname.endsWith('/train.py') ? 200 : 404});
    const path=new URL(url).pathname.endsWith('requirements.lock')?'requirements.lock':'.gpu-control/experiment.json';
    const bytes=path==='requirements.lock'?lockBytes:manifestBytes;
    return new Response(JSON.stringify({type:'file',path,size:bytes.length,encoding:'base64',content:bytes.toString('base64')})); };
  const readiness={admission_enabled:true,free_quota_available:true,account:'example',account_authorized:false,
    personal_namespace_verified:true,personal_dataset_scopes_verified:true,personal_kernel_scopes_verified:true,
    stage_image_digest:stageImage,control_plane_sha:control,
    dataset_sender_ready:true,kernel_sender_ready:true,output_reader_ready:true};
  return {sql,db,env,owner,runId,fingerprint,plan,readiness,close(){globalThis.fetch=oldFetch;sql.close();}};
}
const args=(f)=>({run_id:f.runId,plan_fingerprint:f.fingerprint,approved_plan:f.plan});

function resumePlan(f,run_id=f.runId,owner=f.owner) {
  return handleTrainingTool('training_status',{run_id,resume_prepared:true},{
    env:f.env,owner,isConfigured:()=>true,
    delegate:async()=>assert.fail('plan recovery must not advance or dispatch work'),
    getSourceToken:async()=>assert.fail('plan recovery must not mint a repository token'),
  });
}

test('a second chat can recover the exact eligible Kaggle plan without a new plan, claim or authority',async()=>{
  const f=await fixture();
  try {
    f.sql.prepare('UPDATE training_plans SET registration_id=?').run(f.plan.registration_id);
    const before=f.sql.prepare('SELECT * FROM training_plans').get();
    const changes=()=>f.sql.prepare('SELECT total_changes() AS n').get().n;
    const writes=changes();
    const normal=await handleTrainingTool('training_status',{run_id:f.runId},{env:f.env,owner:f.owner,isConfigured:()=>true});
    assert.equal(normal.approved_plan,undefined);
    for(const r of await Promise.all([resumePlan(f),resumePlan(f)])){
      assert.equal(r.status,'ok');
      assert.deepEqual(r.approved_plan,f.plan);
      assert.equal(r.machine_state.run_id,f.runId);
      assert.equal(r.machine_state.plan_fingerprint,f.fingerprint);
      assert.equal(r.machine_state.expires_at,before.expires_at);
      assert.equal(r.machine_state.submitted,false);
      assert.equal(r.machine_state.resumed_prepared,true);
      assert.equal(r.machine_state.submission_preflight_available,true);
      assert.ok(r.next_allowed_actions.includes('training_submit'));
      assert.equal(validTrainingToolArguments('training_submit',{run_id:f.runId,
        plan_fingerprint:r.machine_state.plan_fingerprint,approved_plan:r.approved_plan},f.env),true);
    }
    assert.equal(changes(),writes);
    assert.deepEqual(f.sql.prepare('SELECT * FROM training_plans').get(),before);
  } finally { f.close(); }
});

test('unavailable, changed or claimed plans cannot be recovered or sent by another chat',async()=>{
  const f=await fixture();
  try {
    f.sql.prepare('UPDATE training_plans SET registration_id=?').run(f.plan.registration_id);
    const deny=r=>{
      assert.equal(r.status,'blocked');
      assert.equal(r.approved_plan,undefined);
      assert.ok(!r.next_allowed_actions.includes('training_submit'));
      assert.doesNotMatch(JSON.stringify(r),/train\.py|owner\/project|lock_text|approved_plan/);
    };
    deny(await resumePlan(f,f.runId,'somebody-else'));
    const control=f.env.MAP_TRAINING_CONTROL_PLANE_SHA;
    f.env.MAP_TRAINING_CONTROL_PLANE_SHA='7'.repeat(40);
    deny(await resumePlan(f));
    f.env.MAP_TRAINING_CONTROL_PLANE_SHA=control;
    f.sql.prepare('INSERT INTO training_authorizations (plan_id,consumed_at) VALUES(?,1)').run(f.runId);
    deny(await resumePlan(f));
    f.sql.exec('DELETE FROM training_authorizations');
    for(const update of ['expires_at=0','dispatch_claimed_at=1','cancelled_at=1','cancel_requested_at=1',
      "dispatch_rejection='stop'","provider_observation_json='{}'","provider_result_json='{}'",
      "fingerprint='bad'","plan_json='{}'","plan_json='unreadable'","registration_id='other'",'cleanup_confirmed_at=1']){
      f.sql.exec('SAVEPOINT plan_case; UPDATE training_plans SET '+update);
      deny(await resumePlan(f));
      f.sql.exec('ROLLBACK TO plan_case; RELEASE plan_case');
    }
    f.sql.exec("UPDATE training_registrations SET source_sha='other'");
    deny(await resumePlan(f));
    assert.equal(f.sql.prepare('SELECT count(*) AS n FROM training_authorizations').get().n,0);
    assert.equal(f.sql.prepare('SELECT count(*) AS n FROM modal_compute_budget_reservations').get().n,0);
  } finally { f.close(); }
});

test('a competing claim during a second chat lookup wins over delivery of the prepared plan',async()=>{
  const f=await fixture();
  try {
    f.sql.prepare('UPDATE training_plans SET registration_id=?').run(f.plan.registration_id);
    let checks=0;
    const r=await handleTrainingTool('training_status',{run_id:f.runId,resume_prepared:true},{
      env:f.env,owner:f.owner,delegate:async()=>assert.fail('do not advance a claimed stage'),
      isConfigured:()=>{
        checks++;
        f.sql.exec('UPDATE training_plans SET dispatch_claimed_at=unixepoch()');
        return true;
      },
    });
    assert.equal(checks,1);
    assert.equal(r.status,'blocked');
    assert.equal(r.blocking_reason,'TRAINING_PENDING_PLAN_UNAVAILABLE');
    assert.equal(r.approved_plan,undefined);
    assert.equal(r.machine_state.submitted,undefined);
    assert.deepEqual(r.next_allowed_actions,['training_list']);
  } finally { f.close(); }
});

async function isolatedFixture() {
  const f=await fixture();
  f.env.OWNER_ISOLATED_KAGGLE_FINGERPRINT=f.fingerprint;
  f.sql.exec(`ALTER TABLE owner_provider_operation_claims ADD COLUMN dataset_id TEXT;
    ALTER TABLE owner_provider_operation_claims ADD COLUMN dataset_version INTEGER;
    ALTER TABLE owner_provider_operation_claims ADD COLUMN binding_sha256 TEXT;
    CREATE TABLE owner_kaggle_sandboxes(plan_id TEXT,owner_id TEXT,fingerprint TEXT,operation TEXT,binding_sha256 TEXT,
      sandbox_id TEXT,stopped_at INTEGER,not_created_at INTEGER,sender_stage TEXT,sender_http_status INTEGER);`);
  f.sql.prepare('UPDATE training_plans SET registration_id=?,dispatch_claimed_at=100 WHERE id=?')
    .run(f.plan.registration_id,f.runId);
  for(const op of ['kaggle_dataset_create','kaggle_kernel_push']) {
    const kernel=op==='kaggle_kernel_push';
    const binding=(kernel?'1':'2').repeat(64);
    f.sql.prepare('INSERT INTO owner_provider_operation_claims VALUES(?,?,?,?,?,?,?,?,?)').run(
      f.runId,f.owner,f.fingerprint,op,kernel?'sending':'completed',kernel?null:1,'owner/gc-source-'+f.runId,
      kernel?1:null,binding);
    f.sql.prepare('INSERT INTO owner_kaggle_sandboxes VALUES(?,?,?,?,?,?,?,?,?,?)').run(
      f.runId,f.owner,f.fingerprint,op,binding,'sb-private'+op,kernel?102:101,null,
      kernel?'sending':null,kernel?403:null);
  }
  f.calls=[];
  f.request=(name,owner=f.owner)=>dispatchMcpTool(name,name==='training_list'?{}:{run_id:f.runId},
    new Request('https://site.invalid/mcp'),f.env,{}, {owner_id:owner},{
      trainingAdapterConfigured:()=>true,trainingDelegate:async()=>{f.calls.push('adapter');throw new Error('no dispatch');},
    });
  return f;
}

test('an expired unsent plan stays identifiable across chats without replaying the isolated Kaggle send',async t=>{
  const f=await isolatedFixture();
  try {
    let now=1798379570;
    t.mock.method(Date,'now',()=>now*1000);
    const id='f'.repeat(32),file='examples/owner_cuda_evaluation.py';
    const plan={...f.plan,provider:'runpod_gpu',manifest:{task:'evaluate',entrypoint:file},
      price_source:'catalog_estimate',provider_resource_id:'not-for-history',
      experiment_overlay:{lock_text:'not-for-history'}};
    f.sql.exec('CREATE TABLE experiment_run_context(owner_id TEXT,run_id TEXT,label TEXT)');
    f.sql.prepare('INSERT INTO experiment_run_context VALUES(?,?,?)').run(f.owner,id,'Linear evaluation');
    f.sql.prepare(`INSERT INTO training_plans(id,registration_id,owner_id,fingerprint,created_at,expires_at,plan_json)
      VALUES(?,?,?,?,?,?,?)`).run(id,f.plan.registration_id,f.owner,'9'.repeat(64),now-599,now+1,JSON.stringify(plan));
    const writes=()=>f.sql.prepare('SELECT total_changes() AS n').get().n;
    const before=writes();
    const active=(await f.request('training_list')).machine_state;
    assert.equal(active.prepared_plans[0].run_id,id);
    assert.equal(active.prepared_plans[0].expires_at_jst,'2026-12-27T22:52:51+09:00');
    assert.equal(Date.parse(active.prepared_plans[0].expires_at_jst),active.prepared_plans[0].expires_at*1000);
    assert.equal(active.expired_unsent_plans,undefined);
    now++;
    const response=await f.request('training_list'),list=response.machine_state;
    assert.deepEqual(list.prepared_plans,[]);
    assert.deepEqual(list.runs,active.runs);
    assert.deepEqual(list.kaggle_recovery,active.kaggle_recovery);
    assert.deepEqual(list.expired_unsent_plans,[{...active.prepared_plans[0],state:'expired',resubmit_allowed:false}]);
    const [expired]=list.expired_unsent_plans;
    assert.deepEqual([expired.entrypoint,expired.run_label,expired.submitted,expired.estimate_only,expired.cleanup_state],
      [file,'Linear evaluation',false,true,'not_required']);
    assert.doesNotMatch(JSON.stringify(expired),/fingerprint|not-for-history|plan_json|lock_text|approved_plan/);
    assert.match(response.human_summary,/未送信.*失効/);
    assert.equal((await f.request('training_list','other')).machine_state.expired_unsent_plans,undefined);
    assert.ok(!response.next_allowed_actions.includes('training_submit'));
    const detail=await trainingPlanState(f.env,f.owner,id);
    assert.equal(detail.machine_state.submitted,false);
    assert.equal(detail.machine_state.resubmit_allowed,false);
    assert.match(detail.human_summary,/未送信.*失効/);
    assert.deepEqual(detail.next_allowed_actions,[]);
    now+=86400;
    assert.equal((await f.request('training_list')).machine_state.expired_unsent_plans,undefined);
    assert.equal(writes(),before);
    assert.deepEqual(f.calls,[]);
  } finally {f.close();}
});

test('active and expired plans have separate bounds and never absorb a claimed, cancelled or contradictory row',async t=>{
  const f=await isolatedFixture();
  try {
    const now=1800000000;
    t.mock.method(Date,'now',()=>now*1000);
    const id=i=>i.toString(16).padStart(32,'0');
    const insert=f.sql.prepare(`INSERT INTO training_plans(id,registration_id,owner_id,fingerprint,plan_json,
      created_at,expires_at,dispatch_claimed_at,cancelled_at,cancel_requested_at,dispatch_rejection,
      provider_observation_json,provider_result_json,cleanup_confirmed_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)`);
    const add=(i,ttl,values={})=>insert.run(id(i),f.plan.registration_id,f.owner,'8'.repeat(64),
      JSON.stringify({...f.plan,manifest:{task:'evaluate',entrypoint:i===1?'../invalid.py':'a.py'}}),
      now-400+i,now+ttl,values.claim??null,values.cancel??null,values.request??null,values.reject??null,
      values.observation??null,values.result??null,values.cleanup??null);
    for(let i=1;i<=8;i++) add(i,-i);
    for(let i=11;i<=22;i++) add(i,i);
    [{claim:now-1},{cancel:now-2},{request:now-2},{reject:'blocked'},
      {observation:'{}'},{result:'{}'},{cleanup:now-1}].forEach((row,i)=>add(i+30,0,row));
    const {machine_state:list}=await f.request('training_list');
    assert.deepEqual(list.prepared_plans.map(x=>x.run_id),[22,21,20,19,18,17,16,15,14,13].map(id));
    assert.deepEqual(list.expired_unsent_plans.map(x=>x.run_id),[1,2,3,4,5].map(id));
    assert.equal(list.expired_unsent_plans[0].entrypoint,undefined);
    assert.equal(list.expired_unsent_plans[1].entrypoint,'a.py');
    assert.deepEqual(list.runs.map(x=>x.run_id),[id(30),f.runId]);
    assert.equal(list.kaggle_recovery.run_id,f.runId);
    assert.equal(list.kaggle_recovery.resubmit_allowed,false);
    assert.deepEqual(f.calls,[]);
  } finally {f.close();}
});

test('a dispatch arriving between the two owner reads supersedes the stale plan row',async()=>{
  const f=await fixture();
  try {
    f.sql.prepare('UPDATE training_plans SET registration_id=? WHERE id=?').run(f.plan.registration_id,f.runId);
    const prepare=f.db.prepare.bind(f.db);
    let claimed=false;
    f.db.prepare=query=>{
      if (!claimed && query.includes('p.dispatch_claimed_at IS NOT NULL')) {
        f.sql.prepare('UPDATE training_plans SET dispatch_claimed_at=? WHERE id=?')
          .run(Math.floor(Date.now()/1000),f.runId);
        claimed=true;
      }
      return prepare(query);
    };
    const {machine_state:list}=await handleTrainingTool('training_list',{},{
      env:f.env,owner:f.owner,delegate:async()=>assert.fail('history must be local'),isConfigured:()=>true});
    assert.equal(claimed,true);
    assert.deepEqual(list.prepared_plans,[]);
    assert.equal(list.expired_unsent_plans,undefined);
    assert.deepEqual(list.runs.map(x=>x.run_id),[f.runId]);
  } finally {f.close();}
});

test('isolated Kaggle history and stale status/result requests use only stored evidence, with no spending or replay',async()=>{
  const f=await isolatedFixture();
  try {
    const mutations=()=>f.sql.prepare('SELECT total_changes() AS n').get().n;
    const before=mutations();
    const list=await f.request('training_list'), history=list.machine_state.kaggle_recovery;
    assert.equal(history.run_id,f.runId);
    assert.equal(history.dataset_receipt_version,1);
    assert.equal(history.kernel_receipt_version,null);
    assert.equal(history.control_senders,'stopped');
    assert.deepEqual(history.sender_diagnostic,{sender_stage:'sending',http_status:403});
    assert.equal(history.cleanup_state,'unknown');
    assert.equal(list.machine_state.runs[0].state,'uncertain');
    assert.equal(list.machine_state.runs[0].automatic_retry_allowed,false);
    const snapshot=await dispatchMcpTool('training_status',{run_id:f.runId,saved_only:true},
      new Request('https://site.invalid/mcp'),f.env,{}, {owner_id:f.owner},{
        trainingAdapterConfigured:()=>assert.fail('history never checks live configuration'),
        trainingDelegate:async()=>assert.fail('history never dispatches'),
      });
    assert.equal(snapshot.status,'blocked');
    assert.equal(snapshot.blocking_reason,'KAGGLE_PREVIOUS_SEND_UNCONFIRMED');
    assert.equal(snapshot.machine_state.state,'uncertain');
    assert.equal(snapshot.machine_state.provider_contacted,false);
    assert.deepEqual(snapshot.machine_state.kaggle_recovery,history);
    assert.deepEqual(snapshot.next_allowed_actions,[]);
    assert.deepEqual(list.machine_state.runs[0].next_allowed_actions,[]);
    assert.ok(!list.next_allowed_actions.includes('training_status'));
    assert.ok(!(await f.request('training_list','unrelated-owner')).machine_state.kaggle_recovery);
    for(const name of ['training_status','experiment_status','experiment_result']) {
      const reply=await f.request(name);
      assert.equal(reply.blocking_reason,'KAGGLE_PREVIOUS_SEND_UNCONFIRMED');
      assert.equal(reply.status,'blocked');
      assert.deepEqual(reply.machine_state.kaggle_recovery,history);
      assert.match(reply.human_summary,/GPU実行と解放は未確認/);
      assert.match(reply.human_summary,/認証エラーとは判断できません/);
      assert.deepEqual(reply.next_allowed_actions,['training_list']);
      assert.equal(reply.machine_state.result_available,false);
      assert.doesNotMatch(JSON.stringify(reply),/sb-private|binding_sha256|plan_fingerprint|gc-source-|approved_plan/);
    }
    assert.deepEqual(f.calls,[]);
    assert.equal(mutations(),before);
    assert.equal(f.sql.prepare('SELECT count(*) AS n FROM owner_kaggle_status_limits').get().n,0);
  } finally {f.close();}
});

function addExperimentHistoryTables(f) {
  f.sql.exec(`CREATE TABLE runs(id TEXT,owner_id TEXT,plan_id TEXT,state TEXT,created_at INTEGER,updated_at INTEGER,
      completed_at INTEGER,cleanup_state TEXT,result_json TEXT,result_artifact_id TEXT,lease_id TEXT,cleanup_receipt_json TEXT);
      CREATE TABLE plans(id TEXT,workload TEXT,repository TEXT,source_sha TEXT,image_digest TEXT,provider TEXT);
      CREATE TABLE gateway_delegated_plans(id TEXT, owner_id TEXT, state TEXT, cancelled_at INTEGER,
        submit_attempted_at INTEGER,provider_state TEXT,provider_response_json TEXT,terminal_at INTEGER,
        created_at INTEGER,updated_at INTEGER,workload TEXT,source_run_id TEXT,approved_plan_json TEXT,expires_at INTEGER);
      UPDATE training_plans SET created_at=97;`);
}

test('filtered experiment history and unsupported cancellation preserve the same uncertain Kaggle record',async()=>{
  const f=await isolatedFixture();
  try {
    addExperimentHistoryTables(f);
    const query=(state,owner=f.owner,provider='kaggle')=>dispatchMcpTool('experiment_list',
      {provider,state,limit:1},new Request('https://site.invalid/mcp'),f.env,{}, {owner_id:owner},{});
    const matched=(await query('uncertain')).experiments;
    assert.equal(matched.length,1);
    assert.equal(matched[0].run_id,f.runId);
    assert.equal(matched[0].cleanup_state,'unknown');
    assert.equal(matched[0].result_available,false);
    assert.equal(matched[0].blocking_reason,'KAGGLE_PREVIOUS_SEND_UNCONFIRMED');
    assert.deepEqual(matched[0].next_allowed_actions,[]);
    assert.equal((await query('uncertain','other')).experiments.length,0);
    assert.equal((await query('uncertain',f.owner,'runpod_gpu')).experiments.length,0);
    assert.equal((await query('running')).experiments.length,0);
    for(const name of ['training_cancel','experiment_cancel']) {
      const response=await f.request(name);
      assert.equal(response.blocking_reason,'PROVIDER_CANCEL_UNSUPPORTED');
      assert.deepEqual(response.next_allowed_actions,['training_list']);
    }
    assert.equal(f.sql.prepare('SELECT cancel_requested_at FROM training_plans').get().cancel_requested_at,null);
    assert.deepEqual(f.calls,[]);
  } finally {f.close();}
});

test('isolated Kaggle records reject ambiguous, cross-owner or incomplete proofs and survive pagination',async()=>{
  const f=await isolatedFixture();
  try {
    const history=async()=>(await f.request('training_list')).machine_state.kaggle_recovery;
    f.sql.exec("UPDATE owner_kaggle_sandboxes SET sender_stage='private text',sender_http_status=503");
    assert.equal((await history()).sender_diagnostic,null);
    for(const change of ["owner_id='other'","binding_sha256='other'","stopped_at=NULL","stopped_at=1","not_created_at=12"]) {
      f.sql.exec("SAVEPOINT wrong; UPDATE owner_kaggle_sandboxes SET "+change+" WHERE operation='kaggle_kernel_push'");
      const facts=await history();
      assert.equal(facts.control_senders,'unknown');
      assert.equal(facts.resubmit_allowed,false);
      assert.equal(facts.dataset_receipt_version,null);
      f.sql.exec("ROLLBACK TO wrong; RELEASE wrong");
    }
    for (let i=0;i<51;i++) f.sql.prepare(`INSERT INTO training_plans(
      id,owner_id,registration_id,fingerprint,plan_json,dispatch_claimed_at) VALUES(?,?,?,?,?,?)`)
      .run(i.toString(16).padStart(32,'0'),f.owner,f.plan.registration_id,String(i).padStart(64,'0'),
        JSON.stringify({...f.plan,provider:'huggingface_space'}),200+i);
    const list=await f.request('training_list');
    assert.equal(list.machine_state.runs.length,50);
    assert.ok(!list.machine_state.runs.some(r=>r.run_id===f.runId));
    assert.ok(list.next_allowed_actions.includes('training_status'));
    assert.equal(list.machine_state.kaggle_recovery.run_id,f.runId);
    f.sql.exec("DROP TABLE owner_kaggle_sandboxes");
    assert.equal((await history()).control_senders,'unknown');
    assert.equal((await f.request('experiment_result')).blocking_reason,'KAGGLE_PREVIOUS_SEND_UNCONFIRMED');
    f.sql.prepare("INSERT INTO owner_kaggle_kernel_observations(plan_id) VALUES(?)").run(f.runId);
    assert.equal(await history(),undefined);
    f.sql.exec('DROP TABLE owner_kaggle_kernel_observations');
    assert.equal((await f.request('training_status')).blocking_reason,'KAGGLE_PREVIOUS_SEND_LOOKUP_UNAVAILABLE');
    assert.deepEqual(f.calls,[]);
  } finally {f.close();}
});

test('unavailable Kaggle evidence blocks unresolved sends consistently without hiding receipts or other providers',async()=>{
  const f=await isolatedFixture();
  try {
    addExperimentHistoryTables(f);
    const query=async state=>(await dispatchMcpTool('experiment_list',{state},new Request('https://site.invalid/mcp'),
      f.env,{}, {owner_id:f.owner},{})).experiments;
    for (const [digit,provider,state] of [['1','kaggle','failed'],['2','kaggle','running'],['3','modal','running'],
      ['4','kaggle','completed_gpu_unverified']]) {
      const id=digit.repeat(32), fp=digit.repeat(64);
      const running=state==='running';
      f.sql.prepare(`INSERT INTO training_plans(id,owner_id,registration_id,fingerprint,plan_json,
        dispatch_claimed_at,created_at,provider_result_json,provider_observation_json) VALUES(?,?,?,?,?,?,?,?,?)`)
        .run(id,f.owner,f.plan.registration_id,fp,JSON.stringify({...f.plan,provider}),110,108,
          running?null:JSON.stringify({state}),running?JSON.stringify({state,kaggle_phase:'running',observed_at:115}):null);
      if (digit==='2') f.sql.prepare('INSERT INTO owner_provider_operation_claims VALUES(?,?,?,?,?,?,NULL,NULL,NULL)')
        .run(id,f.owner,fp,'kaggle_kernel_push','completed',1);
    }
    for (const table of ['owner_kaggle_kernel_observations','owner_provider_operation_claims']){
      f.sql.exec('DROP TABLE '+table);
      const before=f.sql.prepare('SELECT total_changes() AS n').get().n;
      const list=(await f.request('training_list')).machine_state;
      const saved=await handleTrainingTool('training_status',{run_id:f.runId,saved_only:true},{env:f.env,owner:f.owner});
      const live=await f.request('experiment_result');
      for(const response of [live,saved]){
        assert.equal(response.status,'blocked');
        assert.equal(response.machine_state.kaggle_recovery.run_id,f.runId);
      }
      const filtered=await query('uncertain');
      assert.deepEqual(filtered.map(row=>row.run_id),[f.runId]);
      for(const row of [live.machine_state,saved.machine_state,list.runs.find(r=>r.run_id===f.runId),filtered[0]]){
        assert.equal(row.state,'uncertain');
        assert.equal(row.blocking_reason??row.kaggle_recovery.reason,'KAGGLE_PREVIOUS_SEND_LOOKUP_UNAVAILABLE');
        assert.equal(row.resubmit_allowed,false);
      }
      assert.equal((await query('dispatching')).length,0);
      for(const state of ['failed','running','completed_gpu_unverified']){
        const expected=list.runs.filter(row=>row.state===state).map(row=>row.run_id);
        assert.equal(expected.length,state==='running'?2:1);
        assert.deepEqual((await query(state)).map(row=>row.run_id),expected);
      }
      assert.equal((await handleTrainingTool('training_status',{run_id:'2'.repeat(32),saved_only:true},
        {env:f.env,owner:f.owner})).machine_state.state,'running');
      assert.deepEqual(f.calls,[]);
      assert.equal(f.sql.prepare('SELECT total_changes() AS n').get().n,before);
    }
  } finally {f.close();}
});

test('a hold beyond the recovery summary limit stays uncertain on every history page',async()=>{
  const f=await isolatedFixture();
  try {
    addExperimentHistoryTables(f);
    for(let n=1;n<=102;n++){
      const run=n.toString(16).padStart(32,'0'),fp=run.repeat(2);
      f.sql.prepare(`INSERT INTO training_plans(id,owner_id,registration_id,fingerprint,plan_json,
        dispatch_claimed_at,created_at) VALUES(?,?,?,?,?,?,?)`)
        .run(run,f.owner,f.plan.registration_id,fp,JSON.stringify(f.plan),150+n,140+n);
      f.sql.prepare("INSERT INTO owner_provider_operation_claims VALUES(?,?,?,'kaggle_kernel_push','sending',NULL,NULL,NULL,?)")
        .run(run,f.owner,fp,fp);
      f.sql.prepare("INSERT INTO owner_kaggle_sandboxes VALUES(?,?,?,'kaggle_kernel_push',?,'sb-Attempt',300,NULL,'validate',NULL)")
        .run(run,f.owner,fp,fp);
    }
    const list=await f.request('training_list');
    assert.equal(list.machine_state.kaggle_recoveries.length,50);
    assert.equal(list.machine_state.kaggle_recoveries_truncated,true);
    assert.equal(list.machine_state.runs.length,50);
    assert.ok(list.machine_state.runs.every(row=>row.state==='uncertain' && !row.resubmit_allowed));
    assert.ok(!list.next_allowed_actions.includes('training_status'));
    const query=(state,cursor)=>dispatchMcpTool('experiment_list',{provider:'kaggle',state,limit:50,...(cursor?{cursor}:{})},
      new Request('https://site.invalid/mcp'),f.env,{}, {owner_id:f.owner},{});
    let cursor;
    const seen=new Set();
    do {
      const page=await query('uncertain',cursor);
      for(const row of page.experiments){
        assert.equal(row.state,'uncertain');
        assert.equal(row.automatic_retry_allowed,false);
        assert.ok(!seen.has(row.run_id));
        seen.add(row.run_id);
      }
      cursor=page.page.next_cursor;
    } while(cursor);
    assert.equal(seen.size,103);
    assert.equal((await query('dispatching')).experiments.length,0);
    assert.deepEqual(f.calls,[]);
  } finally {f.close();}
});

test('an unobserved Kaggle send suppresses approval and duplicate provider calls for this owner only',async()=>{
  const f=await fixture(), previous='1'.repeat(32), fp='2'.repeat(64);
  try {
    f.env.OWNER_ISOLATED_KAGGLE_FINGERPRINT=fp;
    f.sql.prepare('INSERT INTO training_plans(id,owner_id,fingerprint,plan_json,dispatch_claimed_at) VALUES(?,?,?,?,?)')
      .run(previous,f.owner,fp,JSON.stringify(f.plan),100);
    f.sql.prepare('INSERT INTO owner_provider_operation_claims VALUES(?,?,?,?,?,?)')
      .run(previous,f.owner,fp,'kaggle_kernel_push','sending',null);
    assert.equal(await pendingKaggleSend(f.env,'other'),null);
    assert.equal(await pendingKaggleSend({...f.env,OWNER_ISOLATED_KAGGLE_FINGERPRINT:'a'.repeat(64)},f.owner),null);
    const first=await prepareTrainingPlan(f.env,f.owner,{provider:'kaggle',
      registration_id:f.plan.registration_id,idempotency_key:'distinct-new-kaggle-plan'},async()=>null,()=>true);
    const id=first.machine_state.run_id;
    const status=await trainingPlanState(f.env,f.owner,id,false,()=>true);
    for(const reply of [first,status]){
      assert.equal(reply.status,'blocked');
      assert.equal(reply.next_allowed_actions[0],'training_list');
      assert.equal(reply.blocking_reason,'KAGGLE_PREVIOUS_SEND_UNCONFIRMED');
      assert.equal(reply.machine_state.possible_previous_run_id,previous);
      assert.equal(reply.machine_state.submission_preflight_available,false);
      assert.equal(reply.machine_state.resubmit_allowed,false);
      assert.ok(!reply.next_allowed_actions.includes('training_submit'));
    }
    const calls=[];
    const res=await submitTrainingPlan(f.env,f.owner,args(f),async()=>calls.push('provider'),
      ()=>true,async()=>calls.push('source'));
    assert.equal(res.blocking_reason,'KAGGLE_PREVIOUS_SEND_UNCONFIRMED');
    assert.deepEqual(res.next_allowed_actions,['training_list']);
    assert.deepEqual(calls,[]);
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
    assert.equal(f.sql.prepare('SELECT count(*) n FROM training_authorizations').get().n,0);
    assert.equal(f.sql.prepare('SELECT state FROM owner_provider_operation_claims').get().state,'sending');
    f.sql.prepare('INSERT INTO owner_kaggle_kernel_observations(plan_id) VALUES(?)').run(previous);
    assert.equal(await pendingKaggleSend(f.env,f.owner),null);
    f.sql.exec('DROP TABLE owner_kaggle_kernel_observations');
    assert.equal((await pendingKaggleSend(f.env,f.owner)).reason,'KAGGLE_PREVIOUS_SEND_LOOKUP_UNAVAILABLE');
  } finally { f.close(); }
});

test('preview distinguishes preparing an exact candidate from provider execution readiness', async()=>{
  const f=await fixture({task:'evaluate'});
  try {
    const input={provider:'kaggle',registration_id:f.plan.registration_id};
    const ready=await previewTrainingPlan(f.env,f.owner,input,async()=>null);
    assert.equal(ready.status,'blocked');
    assert.equal(ready.machine_state.execution_available,false);
    assert.equal(ready.machine_state.plan_prepare_available,true);
    assert.deepEqual(ready.next_allowed_actions,['training_prepare']);
    const noImage=await previewTrainingPlan({...f.env,OWNER_KAGGLE_STAGE_IMAGE_ID:undefined},f.owner,input,async()=>null);
    assert.equal(noImage.machine_state.plan_prepare_available,undefined);
    assert.deepEqual(noImage.next_allowed_actions,[]);
    const hf=await previewTrainingPlan(f.env,f.owner,{...input,provider:'huggingface_space'},async()=>null);
    assert.equal(hf.machine_state.plan_prepare_available,true);
    assert.equal(hf.machine_state.execution_available,false);
    assert.deepEqual(hf.next_allowed_actions,['training_prepare']);
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
  } finally {f.close();}
});

test('owner Kaggle plans use the provider canonical lowercase account', async()=>{
  const f=await fixture();
  try {
    f.env.OWNER_KAGGLE_ACCOUNT='Example';
    const result=await prepareTrainingPlan(f.env,f.owner,{provider:'kaggle',
      registration_id:f.plan.registration_id,idempotency_key:'canonical-account-01'},async()=>null,()=>true);
    assert.equal(result.machine_state.state,'prepared');
    assert.equal(result.approved_plan.kaggle_owner,'example');
    assert.equal(result.approved_plan.paid_fallback_allowed,false);
  } finally {f.close();}
});

test('explicit free provider can prepare an owned legacy registration only after source access is checked', async()=>{
  const f=await fixture({task:'evaluate'});
  try {
    f.sql.prepare('UPDATE training_registrations SET execution_kind=? WHERE id=?')
      .run('map_training',f.plan.registration_id);
    let checks=0;
    const token=async(repository)=>{ assert.equal(repository,f.plan.repository); checks++; return 'scoped-token'; };
    for (const provider of ['kaggle','huggingface_space']) {
      const input={provider,registration_id:f.plan.registration_id,idempotency_key:`legacy-${provider}`};
      const preview=await previewTrainingPlan(f.env,f.owner,input,token);
      assert.equal(preview.machine_state.plan_prepare_available,true);
      const result=await prepareTrainingPlan(f.env,f.owner,input,token,()=>true);
      assert.equal(result.machine_state.state,'prepared');
      assert.equal(result.approved_plan.execution_kind,'owner_selected_python');
      assert.equal(result.approved_plan.provider,provider);
      assert.equal(result.approved_plan.commit,f.plan.commit);
      assert.equal(result.approved_plan.paid_fallback_allowed,false);
    }
    assert.equal(checks,4);
    assert.equal(f.sql.prepare('SELECT execution_kind FROM training_registrations WHERE id=?')
      .get(f.plan.registration_id).execution_kind,'map_training');
    await assert.rejects(previewTrainingPlan(f.env,'other',{provider:'kaggle',registration_id:f.plan.registration_id},token),/TRAINING_REGISTRATION_NOT_FOUND/);
    const denied=await previewTrainingPlan(f.env,f.owner,{provider:'kaggle',registration_id:f.plan.registration_id},async()=>{throw Error('access denied');});
    assert.equal(denied.blocking_reason,'TRAINING_GITHUB_LOOKUP_FAILED');
  } finally { f.close(); }
});

test('owner ZeroGPU evaluation plan is saved and cannot trigger another provider', async()=>{
  const f=await fixture({task:'evaluate'}), calls=[];
  try {
    const input={provider:'huggingface_space',registration_id:f.plan.registration_id,idempotency_key:'hf-draft-one'};
    const result=await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true);
    assert.equal(result.machine_state.state,'prepared');
    assert.equal(result.machine_state.executable,false);
    assert.deepEqual(result.machine_state.execution_blockers, ['source_transport_unverified', 'isolation_unverified', 'quota_unverified', 'result_recovery_unverified']);
    assert.equal(result.approved_plan.commit,f.plan.commit);
    assert.equal(result.approved_plan.manifest.task,'evaluate');
    assert.equal(result.approved_plan.provider_max_cost_microusd,0);
    assert.equal(result.approved_plan.paid_fallback_allowed,false);
    assert.equal(result.machine_state.provider_cost_cap_verified,false);
    assert.equal(result.machine_state.prepaid_credit_spend_possible,true);
    assert.match(result.human_summary,/プリペイド残高を消費/);
    assert.equal(result.approved_plan.staging_and_control_cost,'unknown');
    assert.ok(!result.next_allowed_actions.includes('training_submit'));
    const status=await trainingPlanState(f.env,f.owner,result.machine_state.run_id,false,()=>true);
    assert.equal(status.blocking_reason,'OWNER_SELECTED_PROVIDER_NOT_READY');
    assert.equal(status.machine_state.provider_cost_cap_verified,false);
    assert.equal(status.machine_state.prepaid_credit_spend_possible,true);
    assert.match(status.human_summary,/プリペイド残高を消費/);
    const submit=await submitTrainingPlan(f.env,f.owner,{run_id:result.machine_state.run_id,
      plan_fingerprint:result.machine_state.plan_fingerprint,approved_plan:result.approved_plan},
      async (...x)=>calls.push(x),()=>true,async()=>{throw Error('no token call');});
    assert.equal(submit.blocking_reason,'OWNER_SELECTED_PROVIDER_NOT_READY');
    assert.equal(calls.length,0);
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
    const repeat=await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true);
    assert.equal(repeat.machine_state.run_id,result.machine_state.run_id);
    await assert.rejects(prepareTrainingPlan(f.env,'other',input,async()=>null,()=>true),/TRAINING_REGISTRATION_NOT_FOUND/);
    const cancelled=await handleTrainingTool('training_cancel',{run_id:result.machine_state.run_id},
      {env:f.env,owner:f.owner,delegate:async()=>assert.fail('draft cancellation must stay local'),isConfigured:()=>true});
    assert.equal(cancelled.machine_state.state,'cancelled');
    assert.equal(cancelled.machine_state.cleanup_state,'not_required');
  } finally {f.close();}
});

test('owner list and status agree on a large observation but list never includes its payload', async()=>{
  const f=await fixture();
  try {
    const store=f.sql.prepare('UPDATE training_plans SET registration_id=?,dispatch_claimed_at=1,provider_observation_json=? WHERE id=?');
    const cases=[
      [{state:'completed_gpu_unverified',observed_at:2},'completed_gpu_unverified'],
      [{state:'uncertain',observed_at:3},'uncertain'],
      [{state:'uncertain',observed_at:'bad'},'dispatching'],
    ];
    for(const [record,expected] of cases) {
      store.run(f.plan.registration_id,JSON.stringify({...record,detail:'untrusted'.repeat(1024)}),f.runId);
      const list=await handleTrainingTool('training_list',{},{
        env:f.env,owner:f.owner,delegate:async()=>assert.fail('local history only'),isConfigured:()=>true});
      const item=list.machine_state.runs.find(row=>row.run_id===f.runId);
      const single=await trainingPlanState(f.env,f.owner,f.runId,false,()=>true);
      assert.equal(item.state,expected);
      assert.equal(single.machine_state.state,expected);
      assert.equal(item.cleanup_state,single.machine_state.cleanup_state);
      assert.equal(item.result_available,false);
      assert.equal(JSON.stringify(item).includes('untrusted'),false);
    }
  } finally { f.close(); }
});

test('RunPod preview and prepare agree on public package estimates and keep them out of signed plans',async()=>{
  const f=await fixture();
  try {
    const {PUBLIC_WHEELS}=await import('./owner_runpod_wheels.generated.js');
    const stack=['torch==2.10.0','nvidia-cublas-cu12==12.8.4.1','nvidia-cudnn-cu12==9.10.2.21'];
    Object.assign(f.env,{OWNER_RUNPOD_WORKER_IMAGE:'example/owner@sha256:'+'a'.repeat(64),
      OWNER_RUNPOD_ENDPOINT_ID:'endpoint-1234',OWNER_RUNPOD_GPU_PROFILE:'T4',
      OWNER_RUNPOD_MAX_HOURLY_MICROUSD:'500000',
      OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT:String(Math.floor(Date.now()/1000)+500)});
    const input={provider:'runpod_gpu',registration_id:f.plan.registration_id,idempotency_key:'runpod-public-size',
      experiment_manifest:{...f.plan.manifest,dependencies_lock:'.gpu-control/generated-requirements.lock'},
      dependency_lock_text:stack.map(k=>k+' --hash=sha256:'+PUBLIC_WHEELS[k][0]).join('\n')+'\n'};
    const upstream=globalThis.fetch;
    globalThis.fetch=async (url,options)=>{
      assert.equal(new URL(url).hostname,'api.github.com');
      return upstream(url,options);
    };
    const preview=await previewTrainingPlan(f.env,f.owner,input,async()=>null);
    const prepared=await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true);
    for(const response of [preview,prepared]) {
      assert.equal(response.machine_state.dependency_transfer.public_metadata.estimated_over_limit,true);
      assert.equal(response.machine_state.dependency_transfer.wheelhouse_bytes,null);
      assert.match(response.human_summary,/上限を超える見込み/);
      assert.ok(!response.next_allowed_actions.includes('training_submit'));
    }
    assert.deepEqual(prepared.machine_state.dependency_transfer,preview.machine_state.dependency_transfer);
    assert.doesNotMatch(JSON.stringify(prepared.approved_plan),/public_metadata|estimated_total_bytes|dependency_transfer/);
  } finally { f.close(); }
});

test('owner RunPod draft is source-bound, recoverable, and cannot dispatch while unverified',async()=>{
  const f=await fixture(),calls=[];
  try {
    Object.assign(f.env,{OWNER_RUNPOD_WORKER_IMAGE:'example/owner@sha256:'+'a'.repeat(64),
      OWNER_RUNPOD_ENDPOINT_ID:'endpoint-1234',OWNER_RUNPOD_GPU_PROFILE:'T4',
      OWNER_RUNPOD_MAX_HOURLY_MICROUSD:'500000',
      OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT:String(Math.floor(Date.now()/1000)+500)});
    const input={provider:'runpod_gpu',registration_id:f.plan.registration_id,idempotency_key:'runpod-owner-draft'};
    const preview=await previewTrainingPlan(f.env,f.owner,input,async()=>null);
    assert.deepEqual(preview.machine_state.dependency_transfer,{
      wheelhouse_limit_bytes:2*1024**3,per_wheel_limit_bytes:1024**3,wheelhouse_bytes:null,
      size_check:'pending_staging',automatic_fallback_allowed:false});
    const budget=preview.machine_state.compute_budget;
    assert.equal(budget.automatic_submission_allowed,false);
    assert.equal(budget.provider_charge_hard_capped,false);
    assert.equal(budget.control_function_cost_included,false);
    assert.equal(budget.estimated_total_compute_microusd,null);
    assert.equal(budget.estimated_headroom_microusd,null);
    const priced={...f.env,OWNER_RUNPOD_STAGE_IMAGE_ID:'im-12345678',
      OWNER_TRAINING_STAGING_HOURLY_MICROUSD:'166000',OWNER_TRAINING_QUOTE_EXPIRES_AT:String(Math.floor(Date.now()/1000)+500)};
    const quote=(await previewTrainingPlan(priced,f.owner,{...input,runtime_seconds:120,max_cost_microusd:500000},async()=>null)).machine_state.compute_budget;
    assert.equal(quote.estimated_total_compute_microusd,Math.ceil(500000*545/3600)+92223);
    assert.equal(quote.estimated_headroom_microusd,500000-quote.estimated_total_compute_microusd);
    const low=await previewTrainingPlan(priced,f.owner,{...input,runtime_seconds:120,max_cost_microusd:quote.estimated_total_compute_microusd-1},async()=>null);
    assert.deepEqual(low.next_allowed_actions,[]);
    assert.equal(preview.machine_state.plan_prepare_available,true);
    assert.equal(preview.machine_state.prepare_effect,'save_estimate_only');
    assert.equal(preview.machine_state.approval_available,false);
    assert.deepEqual(preview.next_allowed_actions,['training_prepare']);
    const result=await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true);
    assert.equal(result.machine_state.state,'prepared');assert.equal(result.machine_state.executable,false);
    assert.equal(result.approved_plan.provider,'runpod_gpu');assert.equal(result.approved_plan.commit,f.plan.commit);
    assert.deepEqual(result.machine_state.dependency_transfer,preview.machine_state.dependency_transfer);
    assert.equal(result.approved_plan.dependency_transfer,undefined);
    assert.equal(result.approved_plan.provider_charge_hard_capped,false);
    assert.ok(!result.next_allowed_actions.includes('training_submit'));
    const list=async owner=>(await handleTrainingTool('training_list',{},{
      env:f.env,owner,delegate:async()=>assert.fail('history must be local'),isConfigured:()=>true})).machine_state;
    const history=await list(f.owner);
    const draft=history.prepared_plans.find(item=>item.run_id===result.machine_state.run_id);
    assert.equal(draft.provider,'runpod_gpu');
    assert.equal(draft.estimate_only,true);
    assert.equal(draft.submitted,false);
    assert.equal(draft.state,'prepared');
    assert.equal('plan_json' in draft,false);
    assert.equal(history.runs.some(item=>item.run_id===draft.run_id),false);
    assert.deepEqual((await list('other')).prepared_plans,[]);
    const state=await trainingPlanState(f.env,f.owner,result.machine_state.run_id,false,()=>true);
    assert.equal(state.blocking_reason,'OWNER_SELECTED_PROVIDER_NOT_READY');
    for(const response of [preview,result,state]) {
      assert.equal(response.machine_state.estimate_only,true);
      assert.equal(response.machine_state.approval_available,false);
      assert.equal(response.machine_state.execution_blocker,'RUNPOD_COST_BOUND_UNVERIFIED');
      assert.ok(response.machine_state.release_requirements.includes('no_automatic_retries'));
      assert.match(response.human_summary,/見積もりのみ/);
      assert.equal(response.machine_state.authorization_url,undefined);
    }
    assert.ok(!state.next_allowed_actions.includes('training_submit'));
    const submit=await submitTrainingPlan(f.env,f.owner,{run_id:result.machine_state.run_id,
      plan_fingerprint:result.machine_state.plan_fingerprint,approved_plan:result.approved_plan},
      async(...x)=>calls.push(x),()=>true,async()=>{throw Error('no token call');});
    assert.equal(submit.blocking_reason,'RUNPOD_COST_BOUND_UNVERIFIED');assert.equal(calls.length,0);
    assert.equal((await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true)).machine_state.run_id,result.machine_state.run_id);
    await assert.rejects(prepareTrainingPlan(f.env,'other',input,async()=>null,()=>true),/TRAINING_REGISTRATION_NOT_FOUND/);
    const cancel=await handleTrainingTool('training_cancel',{run_id:result.machine_state.run_id},
      {env:f.env,owner:f.owner,delegate:async()=>assert.fail('no provider cancel for draft'),isConfigured:()=>true});
    assert.equal((await list(f.owner)).prepared_plans.some(item=>item.run_id===draft.run_id),false);
    assert.equal(cancel.machine_state.state,'cancelled');assert.equal(cancel.machine_state.cleanup_state,'not_required');
  } finally {f.close();}
});

for(const prepaid of [false,true]) test('explicitly enabled RunPod source stage reserves both provider policy and CPU before one signed delegation (prepaid='+prepaid+')',async()=>{
  const f=await fixture(),calls=[];
  try {
    f.sql.exec(`CREATE TABLE owner_runpod_source_stages(plan_id TEXT,owner_id TEXT,fingerprint TEXT,source_commit TEXT,binding_json TEXT);
      CREATE TABLE owner_runpod_input_cleanup(plan_id TEXT); CREATE TABLE owner_runpod_artifacts(plan_id TEXT);
      CREATE TABLE owner_runpod_input_descriptions(plan_id TEXT); CREATE TABLE owner_runpod_upload_stages(plan_id TEXT);
      CREATE TABLE owner_runpod_execution_claims(plan_id TEXT,owner_id TEXT,plan_fingerprint TEXT); CREATE TABLE owner_runpod_claim_credentials(plan_id TEXT);
      CREATE TABLE owner_runpod_inputs(plan_id TEXT);
      CREATE TABLE owner_runpod_multipart_uploads(plan_id TEXT); CREATE TABLE owner_runpod_multipart_parts(plan_id TEXT);
      CREATE TABLE owner_runpod_submissions(plan_id TEXT,owner_id TEXT,plan_fingerprint TEXT,state TEXT);`);
    f.sql.exec(readFileSync(new URL('../drizzle/0073_owner_runpod_submission_observation.sql',import.meta.url),'utf8'));
    const image='ghcr.io/unjuno/gpu-control-runpod-owner@sha256:'+'a'.repeat(64), endpoint='endpoint-1234';
    Object.assign(f.env,{OWNER_RUNPOD_WORKER_IMAGE:image,OWNER_RUNPOD_ENDPOINT_ID:endpoint,
      OWNER_RUNPOD_GPU_PROFILE:'T4',OWNER_RUNPOD_GPU_ID:'NVIDIA T4',OWNER_RUNPOD_GPU_POOL_ID:'T4_POOL',
      OWNER_RUNPOD_MAX_HOURLY_MICROUSD:'500000',OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT:f.env.OWNER_TRAINING_QUOTE_EXPIRES_AT,
      OWNER_RUNPOD_STAGE_IMAGE_ID:f.env.OWNER_KAGGLE_STAGE_IMAGE_ID,OWNER_RUNPOD_RELEASE_ENABLED:'true',
      OWNER_RUNPOD_STAGE_ENABLED:'true',OWNER_RUNPOD_CLAIM_ENDPOINT_ENABLED:'true',OWNER_RUNPOD_SOURCE_STATUS_ENABLED:'true',
      OWNER_RUNPOD_DESCRIBE_ENABLED:'true',OWNER_RUNPOD_UPLOAD_ENABLED:'true',OWNER_RUNPOD_GPU_SUBMIT_ENABLED:'true',
      OWNER_RUNPOD_STATUS_ENABLED:'true',OWNER_RUNPOD_CANCEL_ENABLED:'true',OWNER_RUNPOD_RESULT_READ_ENABLED:'true',
      RUNPOD_STATE_KEY_B64:Buffer.alloc(32,8).toString('base64'),RUNPOD_READ_API_KEY:'test-only-read-with-enough-characters',RUNPOD_OWNER_API_KEY:'test-key-with-enough-characters',
      BUCKET:{async get(){},async put(){},async createMultipartUpload(){},resumeMultipartUpload(){},async head(){},async delete(){}}});
    const githubFetch=globalThis.fetch;
    let endpointAccess=false, inProgress=0,stoppedWorker;
    globalThis.fetch=async(url,options)=>{
      if(String(url).endsWith('/workers') && stoppedWorker) return Response.json({endpointVersion:4,
        workers:[{version:4,status:stoppedWorker,isStale:false}],
        summary:{total:1,running:0,idle:0,initializing:0,throttled:0,unhealthy:0,[stoppedWorker]:1}});
      if(String(url).endsWith('/workers')) return Response.json({workers:[],summary:{total:0,running:0,idle:0,initializing:0,throttled:0,unhealthy:0}});
      if (String(url)===`https://api.runpod.ai/v2/${endpoint}/health`)
        return endpointAccess ? Response.json({jobs:{inQueue:0,inProgress},workers:{running:0}}) : new Response(null,{status:401});
      if (!String(url).startsWith('https://api.runpod.io/')) return githubFetch(url,options);
      const data=String(url).endsWith('/catalog/gpus') ? {gpus:[{id:'NVIDIA T4',pool:'T4_POOL',price:{serverless:0.4}}]} :
        {id:endpoint,type:'QUEUE',image,gpu:{count:1,pools:['T4_POOL']},workers:{min:0,max:1,idleTimeout:5,initTimeout:420},
          timeout:30000,ports:[],networkVolumes:[],mounts:{network:[],global:[],external:[]},args:'',
          env:{GPU_CONTROL_IMAGE_DIGEST:'sha256:'+'a'.repeat(64),GPU_CONTROL_OWNER_CALLBACKS_ENABLED:'true'}};
      return new Response(JSON.stringify(data));
    };
    if (prepaid) f.env.OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT=f.env.OWNER_TRAINING_QUOTE_EXPIRES_AT=String(Math.floor(Date.now()/1000)+6000);
    const input={provider:'runpod_gpu',registration_id:f.plan.registration_id,idempotency_key:'runpod-source-test',
      ...(prepaid?{runtime_seconds:120,max_cost_microusd:1000000,runpod_prepaid_exposure_microusd:15000000}:{})};
    const estimate=await prepareTrainingPlan(f.env,f.owner,{...input,idempotency_key:'estimate-only-rp'},async()=>null,()=>true);
    assert.equal(estimate.approved_plan.provider_charge_hard_capped,false);
    assert.ok(!estimate.next_allowed_actions.includes('training_submit'));
    const reviewedAt=Math.floor(Date.now()/1000);
    f.env.OWNER_RUNPOD_COST_EVIDENCE=prepaid?
      prepaidFixture(estimate.approved_plan,reviewedAt,{expires_at:reviewedAt+3300,covered_until:reviewedAt+5900})
      :reviewedBound(estimate.approved_plan,reviewedAt);
    const inaccessible=await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true);
    assert.ok(!inaccessible.next_allowed_actions.includes('training_submit'));
    endpointAccess=true;
    const {idempotency_key:_key,runpod_prepaid_exposure_microusd:_amount,...request}=input;
    const check=()=>handleTrainingTool('training_preview',request,{env:f.env,owner:f.owner,getSourceToken:async()=>null,
      delegate:async()=>assert.fail('preview must not send'),isConfigured:()=>true});
    for (const [status,reason] of [['throttled','RUNPOD_WAITING_FOR_GPU'],['initializing','RUNPOD_WORKER_INITIALIZING']]) {
      stoppedWorker=status;
      const seen=await check();
      assert.equal(seen.blocking_reason,reason);
      assert.equal(seen.machine_state.submitted,false);
      assert.equal(seen.machine_state.paid_plan_prepare_available,false);
      assert.deepEqual(seen.next_allowed_actions,['training_preview']);
      const pending=await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true);
      assert.equal(pending.blocking_reason,reason);
      assert.equal(pending.machine_state.run_id,inaccessible.machine_state.run_id);
      assert.equal(pending.machine_state.executable,false);
      assert.ok(!pending.next_allowed_actions.includes('training_submit'));
      const retry=await resumePlan(f,pending.machine_state.run_id);
      assert.equal(retry.status,'blocked');
      assert.equal(retry.blocking_reason,reason);
      assert.equal(retry.machine_state.submitted,false);
      assert.equal(retry.machine_state.suggested_poll_seconds,180);
      assert.equal(retry.approved_plan,undefined);
      assert.ok(retry.next_allowed_actions.includes('training_status'));
      assert.ok(!retry.next_allowed_actions.includes('training_submit'));
    }
    stoppedWorker='idle';
    if (prepaid) {
      const current=f.env.OWNER_RUNPOD_COST_EVIDENCE,quote=f.env.OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT;
      const past=Math.floor(Date.now()/1000)-60;
      const expired={...JSON.parse(current),observed_at:past-600,expires_at:past};
      f.env.OWNER_RUNPOD_COST_EVIDENCE=JSON.stringify(expired);
      const blocked=await check();
      assert.equal(blocked.blocking_reason,'RUNPOD_COST_BOUND_UNVERIFIED');
      assert.equal(blocked.machine_state.operator_review_required,'prepaid_review_expired');
      assert.equal(blocked.machine_state.approval_available,false);
      assert.equal(blocked.machine_state.paid_plan_prepare_available,false);
      assert.equal(blocked.machine_state.prepare_effect,'save_estimate_only');
      assert.equal(blocked.machine_state.submitted,false);
      assert.deepEqual(blocked.next_allowed_actions,['training_prepare']);
      assert.match(blocked.machine_state.owner_action,/自動入金/);
      assert.doesNotMatch(JSON.stringify(blocked),/15000000|evidence_sha256|prepaid_option|balance_microusd/);
      stoppedWorker='throttled';
      const both=await check();
      assert.equal(both.blocking_reason,'RUNPOD_COST_BOUND_UNVERIFIED');
      assert.equal(both.machine_state.operator_review_required,'prepaid_review_expired');
      assert.equal(both.machine_state.capacity_wait_reason,'RUNPOD_WAITING_FOR_GPU');
      assert.equal(both.machine_state.suggested_poll_seconds,180);
      assert.equal(both.machine_state.approval_available,false);
      assert.equal(both.machine_state.submitted,false);
      assert.match(both.machine_state.owner_action,/空き/);
      assert.deepEqual(both.next_allowed_actions,['training_preview']);
      stoppedWorker='idle';
      for(const patch of [{commit:'6'.repeat(40)},{repository:'other/repo'},{endpoint_id:'test-other'},
        {entrypoint:'other.py'},{manifest_sha256:'7'.repeat(64)},{lock_sha256:'7'.repeat(64)},
        {runtime_seconds:3000},{image_digest:'sha256:'+'c'.repeat(64)},{auto_top_up:true},{expires_at:'bad'}]){
        f.env.OWNER_RUNPOD_COST_EVIDENCE=JSON.stringify({...expired,...patch});
        const unrelated=await check();
        assert.equal(unrelated.machine_state.operator_review_required,undefined);
        assert.equal(unrelated.machine_state.paid_plan_prepare_available,false);
      }
      f.env.OWNER_RUNPOD_COST_EVIDENCE=current;
      f.env.OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT=String(past);
      const stale=await check();
      assert.equal(stale.status,'blocked');
      assert.equal(stale.machine_state.operator_review_required,'price_review_expired');
      assert.equal(stale.machine_state.compute_budget,undefined);
      assert.deepEqual(stale.next_allowed_actions,[]);
      assert.equal(stale.machine_state.approval_available,false);
      stoppedWorker='initializing';
      const delayed=await check();
      assert.equal(delayed.machine_state.operator_review_required,'price_review_expired');
      assert.equal(delayed.machine_state.capacity_wait_reason,'RUNPOD_WORKER_INITIALIZING');
      assert.equal(delayed.machine_state.paid_plan_prepare_available,false);
      assert.deepEqual(delayed.next_allowed_actions,['training_preview']);
      stoppedWorker='idle';
      endpointAccess=false;
      assert.equal((await check()).machine_state.operator_review_required,undefined);
      endpointAccess=true;
      f.env.OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT=quote;
      assert.equal(calls.length,0);
      assert.equal(f.sql.prepare('SELECT count(*) AS n FROM training_authorizations').get().n,0);
    }
    const readyPreview=await check();
    assert.equal(readyPreview.machine_state.operator_review_required,undefined);
    assert.equal(readyPreview.status,'ok');
    assert.equal(readyPreview.blocking_reason,null);
    assert.equal(readyPreview.machine_state.execution_available,false);
    assert.equal(readyPreview.machine_state.paid_plan_prepare_available,true);
    assert.deepEqual(readyPreview.next_allowed_actions,['training_prepare']);
    stoppedWorker=undefined;
    const prepared=await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true);
    if (prepaid) {
      assert.equal(prepared.machine_state.provider_cost_cap_verified,false);
      assert.equal(prepared.machine_state.prepaid_account_bound_verified,true);
      assert.equal(prepared.machine_state.expires_at,reviewedAt+3300-prepared.approved_plan.staging_max_seconds);
      assert.equal(prepared.machine_state.expires_at,inaccessible.machine_state.expires_at);
      assert.equal(prepared.machine_state.expires_at_jst,new Date((prepared.machine_state.expires_at+32400)*1000)
        .toISOString().replace('.000Z','+09:00'));
      assert.equal(f.sql.prepare('SELECT count(*) AS n FROM training_authorizations').get().n,0);
      assert.match(prepared.human_summary,/15\.000000/);
      const {runpod_prepaid_exposure_microusd:_,...ordinary}=input;
      const omitted=await prepareTrainingPlan(f.env,f.owner,{...ordinary,idempotency_key:'no-exposure-intent'},async()=>null,()=>true);
      assert.ok(!omitted.next_allowed_actions.includes('training_submit'));
      const estimate=await resumePlan(f,omitted.machine_state.run_id);
      assert.equal(estimate.status,'blocked');
      assert.equal(estimate.approved_plan,undefined);
      assert.ok(!estimate.next_allowed_actions.includes('training_submit'));
    }
    assert.equal(prepared.machine_state.run_id,inaccessible.machine_state.run_id);
    assert.ok(prepared.next_allowed_actions.includes('training_submit'));
    const {run_id:runId,plan_fingerprint:fingerprint}=prepared.machine_state;
    assert.ok((await trainingPlanState(f.env,f.owner,runId,false,()=>true)).next_allowed_actions.includes('training_submit'));
    const resumed=await resumePlan(f,runId);
    assert.deepEqual(resumed.approved_plan,prepared.approved_plan);
    assert.equal(resumed.machine_state.expires_at_jst,prepared.machine_state.expires_at_jst);
    assert.equal(resumed.machine_state.plan_fingerprint,fingerprint);
    assert.equal(resumed.machine_state.exact_paid_plan_approval_required,true);
    if(prepaid) {
      assert.match(resumed.human_summary,/15\.000000/);
    }
    const submit={run_id:runId,plan_fingerprint:fingerprint,approved_plan:resumed.approved_plan};
    const delegate=async(...args)=>{calls.push(args);return {state:'preparing'};};
    inProgress=1;
    assert.ok(!(await trainingPlanState(f.env,f.owner,runId,false,()=>true)).next_allowed_actions.includes('training_submit'));
    const unavailable=await resumePlan(f,runId);
    assert.equal(unavailable.approved_plan,undefined);
    assert.ok(!unavailable.next_allowed_actions.includes('training_submit'));
    const busy=await submitTrainingPlan(f.env,f.owner,submit,delegate,()=>true,async()=>null);
    assert.equal(busy.blocking_reason,'RUNPOD_QUEUE_NOT_EMPTY_OR_UNKNOWN');
    inProgress=0;
    endpointAccess=false;
    const denied=await submitTrainingPlan(f.env,f.owner,submit,delegate,()=>true,async()=>null);
    assert.equal(denied.blocking_reason,'RUNPOD_OWNER_ACCESS_UNVERIFIED');
    assert.equal(calls.length,0);
    assert.equal(f.sql.prepare('SELECT count(*) AS n FROM modal_compute_budget_reservations WHERE run_id=?').get(runId).n,0);
    endpointAccess=true;
    const result=await submitTrainingPlan(f.env,f.owner,submit,delegate,()=>true,async()=>null);
    assert.equal(result.machine_state.state,'staging');assert.equal(calls.length,1);
    const afterSubmit=await resumePlan(f,runId);
    assert.equal(afterSubmit.blocking_reason,'TRAINING_PENDING_PLAN_UNAVAILABLE');
    assert.equal(afterSubmit.approved_plan,undefined);
    assert.equal(calls.length,1);
    if(prepaid) {
      const auth=f.sql.prepare('SELECT expires_at,authorized_at,consumed_at FROM training_authorizations WHERE plan_id=?').get(runId);
      assert.equal(auth.expires_at-auth.authorized_at,600);
      assert.ok(auth.expires_at<prepared.machine_state.expires_at);
      assert.ok(auth.consumed_at);
    }
    assert.equal(calls[0][2],'training_submit');
    assert.equal(calls[0][3].staging_budget_reservation.reserved_microusd,200000);
    assert.equal(f.sql.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?').get(runId).reserved_microusd,200000);
    assert.equal(f.sql.prepare('SELECT provider,dispatch_claimed_at FROM (SELECT json_extract(plan_json,\'$.provider\') provider,dispatch_claimed_at FROM training_plans WHERE id=?)').get(runId).provider,'runpod_gpu');
    await submitTrainingPlan(f.env,f.owner,submit,delegate,()=>true,async()=>null);
    assert.equal(calls.length,1);
    const reason='RUNPOD_DEPENDENCY_SIZE_EXCEEDED';
    let reads=0;
    const inspect=(tool,params)=>handleTrainingTool(tool,params,{env:f.env,owner:f.owner,
      delegate:async(_env,_owner,action)=>{assert.equal(action,'training_status');reads++;return {state:'blocked',reason};},
      isConfigured:()=>true});
    for(let i=0;i<2;i++) {
      const persisted=await inspect('training_status',{run_id:runId});
      assert.equal(persisted.blocking_reason,reason);
      assert.equal(persisted.status,'blocked');
      assert.equal(persisted.machine_state.staging_cleanup_state,'confirmed');
      assert.equal(persisted.machine_state.submitted,false);
      assert.equal(persisted.machine_state.resubmit_allowed,false);
    }
    const row=(await inspect('training_list',{})).machine_state.runs.find(x=>x.run_id===runId);
    assert.equal(row.reason,reason);
    assert.equal(row.staging_reservation_retained,true);
    assert.equal(row.cleanup_state,'not_required');
    assert.equal(reads,1);
    assert.equal(f.sql.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?').get(runId).reserved_microusd,200000);
  } finally {f.close();}
});

test('optional ZeroGPU quota preflight is bounded and never enables dispatch', async()=>{
  const f=await fixture({task:'evaluate'}), calls=[];
  try {
    const prepared=await prepareTrainingPlan(f.env,f.owner,{provider:'huggingface_space',registration_id:f.plan.registration_id,
      idempotency_key:'hf-quota-check'},async()=>null,()=>true);
    f.env.OWNER_HF_QUOTA_PREFLIGHT_ENABLED='true';
    const input={run_id:prepared.machine_state.run_id,plan_fingerprint:prepared.machine_state.plan_fingerprint,approved_plan:prepared.approved_plan};
    const delegate=async (_env,owner,tool,args)=>{ calls.push({owner,tool,args}); return {machine_state:{owner_hf_readiness:{
      quota_state:'sufficient',quota_observation_only:true,execution_available:false,
      provider_cost_cap_verified:false,configured_account_match:true,isolation_verified:false}}}; };
    f.sql.prepare("INSERT INTO owner_kaggle_status_limits VALUES('workspace',?,?,60)").run(Math.floor(Date.now()/1000),Math.floor(Date.now()/1000));
    const result=await submitTrainingPlan(f.env,f.owner,input,delegate,()=>true);
    assert.equal(result.blocking_reason,'OWNER_SELECTED_PROVIDER_NOT_READY');
    assert.equal(result.machine_state.quota_state,'sufficient');
    assert.equal(result.machine_state.execution_available,false);
    assert.deepEqual(calls,[{owner:f.owner,tool:'experiment_capabilities',args:{owner_hf_readiness:{runtime_seconds:60}}}]);
    const retry=await submitTrainingPlan(f.env,f.owner,input,delegate,()=>true);
    assert.equal(retry.machine_state.quota_state,'unknown');
    assert.equal(retry.blocking_reason,'HF_LOCAL_OBSERVATION_LIMIT');
    assert.equal(retry.machine_state.provider_contacted,false);
    assert.ok(Number.isSafeInteger(retry.machine_state.retry_at_unix_seconds));
    assert.deepEqual(retry.next_allowed_actions,['training_status']);
    assert.equal(calls.length,1); // HF cooldown fences repeated billable calls
    assert.equal(f.sql.prepare("SELECT call_count FROM owner_kaggle_status_limits WHERE scope='workspace'").get().call_count,60);
    assert.equal(f.sql.prepare("SELECT call_count FROM owner_hf_quota_limits WHERE scope='workspace'").get().call_count,1);
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
  } finally {f.close();}
});

test('HF quota observation rejects another or unverified account', async()=>{
  const f=await fixture({task:'evaluate'});
  try {
    const prepared=await prepareTrainingPlan(f.env,f.owner,{provider:'huggingface_space',registration_id:f.plan.registration_id,
      idempotency_key:'hf-quota-mismatch'},async()=>null,()=>true);
    f.env.OWNER_HF_QUOTA_PREFLIGHT_ENABLED='true';
    const delegate=async ()=>({machine_state:{owner_hf_readiness:{quota_state:'sufficient',
      quota_observation_only:true,execution_available:false,provider_cost_cap_verified:false,
      configured_account_match:false,isolation_verified:false}}});
    const result=await submitTrainingPlan(f.env,f.owner,{run_id:prepared.machine_state.run_id,
      plan_fingerprint:prepared.machine_state.plan_fingerprint,approved_plan:prepared.approved_plan},delegate,()=>true);
    assert.equal(result.machine_state.quota_state,'unknown');
    assert.equal(result.machine_state.execution_available,false);
  } finally {f.close();}
});

test('a dispatched HF draft without a bound authorization cannot reach the Modal delegate', async()=>{
  const f=await fixture({task:'evaluate'}),calls=[];
  try {
    const prepared=await prepareTrainingPlan(f.env,f.owner,{provider:'huggingface_space',registration_id:f.plan.registration_id,
      idempotency_key:'hf-no-fallback'},async()=>null,()=>true);
    f.sql.prepare('UPDATE training_plans SET dispatch_claimed_at=1 WHERE id=?').run(prepared.machine_state.run_id);
    const result=await handleTrainingTool('training_status',{run_id:prepared.machine_state.run_id},
      {env:f.env,owner:f.owner,isConfigured:()=>true,delegate:async (...args)=>calls.push(args)});
    assert.equal(result.blocking_reason,'HF_EXECUTION_BINDING_INVALID');
    assert.equal(result.machine_state.cleanup_state,'unknown');
    assert.deepEqual(calls,[]);
    for (const [name,args] of [
      ['training_checkpoint',{run_id:prepared.machine_state.run_id,offset:0,max_bytes:8}],
      ['training_artifact',{run_id:prepared.machine_state.run_id,artifact_id:'a'.repeat(64),offset:0,max_bytes:8}],
    ]) {
      await assert.rejects(handleTrainingTool(name,args,
        {env:f.env,owner:f.owner,isConfigured:()=>true,delegate:async (...items)=>calls.push(items)}),
      /HF_ARTIFACT_READBACK_UNAVAILABLE/);
    }
    assert.deepEqual(calls,[]);
  } finally {f.close();}
});

for(const push of [false,true]) test('a bound HF result is saved once without inventing GPU use or cleanup, push='+push, async()=>{
  const f=await fixture({task:'evaluate'}),calls=[];
  try {
    const prepared=await prepareTrainingPlan(f.env,f.owner,{provider:'huggingface_space',registration_id:f.plan.registration_id,
      expected_space_revision:'1'.repeat(40),idempotency_key:'hf-result-binding'},async()=>null,()=>true);
    const run=prepared.machine_state.run_id,now=Math.floor(Date.now()/1000),claimed=now-1;
    const plan=prepared.approved_plan,json=JSON.stringify(plan),fp=prepared.machine_state.plan_fingerprint;
    assert.equal(plan.control_plane_sha,f.env.MAP_TRAINING_CONTROL_PLANE_SHA);
    assert.match(plan.image_digest,/^hf-python-sha256:[0-9a-f]{64}$/);
    assert.equal(plan.provider_resource_id,'gpu-control-provider-adapter/owner_hf_evaluation');
    assert.equal(plan.max_cost_microusd,0);
    assert.equal(prepared.next_allowed_actions.includes('training_submit'),false);
    assert.equal(await authorizeTrainingMcpSubmit(f.db,f.owner,run,fp,'9'.repeat(40),claimed),false);
    assert.equal(await authorizeTrainingMcpSubmit(f.db,f.owner,run,fp,plan.control_plane_sha,claimed),true);
    const auth=await getTrainingAuthorization(f.db,f.owner,run,fp);
    const claim=()=>claimTrainingDispatch(f.db,f.owner,run,fp,claimed,1000000,auth,1000000,
      {source:'owner_selected_training',kind:'owner_hf_evaluation'});
    const attempts=await Promise.all([claim(),claim()]);
    assert.deepEqual(attempts.filter(Boolean).map(row=>row.plan_json),[json]);
    assert.equal(await claim(),null);
    f.sql.exec(readFileSync(new URL('../drizzle/0078_owner_hf_execution_claims.sql',import.meta.url),'utf8'));
    const receive=(revision=plan.expected_space_revision,time=now)=>
      claimOwnerHfExecution(f.db,f.owner,run,fp,revision,time);
    assert.equal(await receive('9'.repeat(40)),false);
    assert.equal(await receive(undefined,now+86400),false);
    await assert.rejects(claimOwnerHfExecution(f.db,'other',run,fp,plan.expected_space_revision,now),/RUN_NOT_FOUND/);
    f.sql.prepare('UPDATE training_plans SET cancel_requested_at=? WHERE id=?').run(now,run);
    assert.equal(await receive(),false);
    f.sql.prepare('UPDATE training_plans SET cancel_requested_at=NULL WHERE id=?').run(run);
    f.sql.exec("UPDATE provider_free_policies SET paid_fallback_allowed=1 WHERE provider='huggingface_space'");
    assert.equal(await receive(),false);
    f.sql.exec("UPDATE provider_free_policies SET paid_fallback_allowed=0 WHERE provider='huggingface_space'");
    const {handleOwnerHfClaim}=await import('./owner_hf_claim_routes.js');
    const key=Buffer.alloc(32,7), revision=plan.expected_space_revision;
    const settings={...f.env,OWNER_HF_RESULT_READ_ENABLED:'true',OWNER_HF_EXPECTED_SPACE_REVISION:revision,
      OWNER_HF_CLAIM_KEY_B64:key.toString('base64')};
    const signature=createHmac('sha256',key).update(['gpu-control/hf-eval-claim/v1',run,fp,revision,now].join('\n')).digest('hex');
    const route=async(change={},time=now)=>handleOwnerHfClaim(new Request('https://example.invalid/internal/hf/evaluation-claim',
      {method:'POST',headers:{'content-type':'application/json'},
       body:JSON.stringify({run_id:run,fingerprint:fp,revision,issued_at:now,signature,...change})}),settings,time);
    assert.equal((await route()).status,404);
    settings.OWNER_HF_CLAIM_ENABLED='true';
    for (const change of [{signature:'0'.repeat(64)},{owner:f.owner},{revision:'9'.repeat(40)},{issued_at:now+1}])
      assert.equal((await route(change)).status,403);
    assert.equal((await route({},now+31)).status,403);
    const answers=await Promise.all([route(),route()]);
    assert.deepEqual(answers.map(r=>r.status).sort(),[200,403]);
    assert.equal(await answers.find(r=>r.ok).text(),'{"accepted":true}');
    assert.equal(await receive(),false);
    f.env.OWNER_HF_RESULT_READ_ENABLED='true';
    const absent=await handleTrainingTool('training_status',{run_id:run},
      {env:f.env,owner:f.owner,isConfigured:()=>true,delegate:async (_env,_owner,tool,args)=>{
        assert.equal(tool,'training_status');
        assert.deepEqual(args.owner_hf_result_request,{});
        return {state:'unknown',reason:'HF_RESULT_NOT_OBSERVED'};
      }});
    assert.equal(absent.blocking_reason,'HF_RESULT_NOT_OBSERVED');
    assert.equal(absent.machine_state.resubmit_allowed,false);
    assert.equal(absent.machine_state.cleanup_state,'unknown');
    assert.deepEqual(absent.next_allowed_actions,['training_status']);
    const receipt={owner:f.owner,run_id:run,plan_fingerprint:fp,source_commit:plan.commit,report_sha256:'f'.repeat(64),
      result:{state:'completed_gpu_unverified',gpu_used:null,exit_code:0,checkpoint:null,
        metrics:{filename:'metrics.json',size_bytes:12,sha256:'a'.repeat(64),values:{score:0.5}},artifacts:[],
        output:'',output_truncated:false,cleanup:'unknown'}};
    receipt.tensor_observation={run_id:run,plan_fingerprint:fp,space_revision:plan.expected_space_revision,
      report_sha256:receipt.report_sha256,commands:6,synchronized_cuda_matmuls:2};
    const forged={...receipt.result,state:'failed',exit_code:1,execution_kind:'owner_selected_python',
      report_sha256:receipt.report_sha256,metrics:{...receipt.result.metrics,values:{score:Infinity}}};
    assert.equal(await persistTrainingTerminalResult(f.db,f.owner,run,fp,forged,now,
      {allowHfEvaluation:true,expectedPlanJson:json}),false);
    assert.equal(f.sql.prepare('SELECT provider_result_json FROM training_plans WHERE id=?').get(run).provider_result_json,null);
    const delegate=async (_env,owner,tool,args)=>{calls.push(tool);assert.equal(owner,f.owner);
      assert.equal(args.run_id,run);assert.equal(args.saved_plan_json,json);assert.deepEqual(args.approved_plan,{...plan,run_id:run});
      return receipt;};
    const race=await handleTrainingTool('training_status',{run_id:run},
      {env:f.env,owner:f.owner,isConfigured:()=>true,delegate:async (...args)=>{
        const value=await delegate(...args);
        f.sql.prepare('UPDATE training_plans SET plan_json=? WHERE id=?').run(JSON.stringify({...plan,commit:'9'.repeat(40)}),run);
        return value;
      }});
    assert.equal(race.blocking_reason,'HF_RESULT_READBACK_UNAVAILABLE');
    assert.equal(f.sql.prepare('SELECT provider_result_json FROM training_plans WHERE id=?').get(run).provider_result_json,null);
    f.sql.prepare('UPDATE training_plans SET plan_json=? WHERE id=?').run(json,run);
    const authRace=await handleTrainingTool('training_status',{run_id:run},
      {env:f.env,owner:f.owner,isConfigured:()=>true,delegate:async (...args)=>{
        const value=await delegate(...args);
        f.sql.prepare('UPDATE training_authorizations SET consumed_at=NULL WHERE plan_id=?').run(run);
        return value;
      }});
    assert.equal(authRace.blocking_reason,'HF_RESULT_READBACK_UNAVAILABLE');
    assert.equal(f.sql.prepare('SELECT provider_result_json FROM training_plans WHERE id=?').get(run).provider_result_json,null);
    f.sql.prepare('UPDATE training_authorizations SET consumed_at=? WHERE plan_id=?').run(claimed,run);
    for (const [column,value] of [['cleanup_confirmed_at',now],['dispatch_rejection','blocked']]) {
      const raced=await handleTrainingTool('training_status',{run_id:run},
        {env:f.env,owner:f.owner,isConfigured:()=>true,delegate:async (...args)=>{
          const result=await delegate(...args);
          f.sql.prepare(`UPDATE training_plans SET ${column}=? WHERE id=?`).run(value,run);
          return result;
        }});
      assert.equal(raced.blocking_reason,'HF_RESULT_READBACK_UNAVAILABLE');
      assert.equal(f.sql.prepare('SELECT provider_result_json FROM training_plans WHERE id=?').get(run).provider_result_json,null);
      f.sql.prepare(`UPDATE training_plans SET ${column}=NULL WHERE id=?`).run(run);
    }
    if (push) {
      const {handleOwnerHfReceipt}=await import('./owner_hf_receipt_route.js');
      const send=async (value,change={},time=now)=>{
        const receipt_json=JSON.stringify(value);
        const mac=createHmac('sha256',key).update(['gpu-control/hf-eval-receipt/v1',now,receipt_json].join('\n')).digest('hex');
        return handleOwnerHfReceipt(new Request('https://example.invalid/internal/hf/evaluation-receipt',
          {method:'POST',headers:{'content-type':'application/json'},
           body:JSON.stringify({receipt_json,issued_at:now,signature:mac,...change})}),settings,time);
      };
      assert.equal((await send(receipt,{signature})).status,403);
      assert.equal((await send(receipt,{},now+31)).status,403);
      assert.equal((await send({...receipt,owner:'other'})).status,403);
      f.sql.prepare('UPDATE owner_hf_execution_claims SET space_revision=? WHERE plan_id=?').run('9'.repeat(40),run);
      assert.equal((await send(receipt)).status,403);
      f.sql.prepare('UPDATE owner_hf_execution_claims SET space_revision=? WHERE plan_id=?').run(revision,run);
      assert.equal((await send(receipt)).status,200);
      assert.equal((await send(receipt)).status,200);
      assert.equal((await send({...receipt,result:{...receipt.result,output:'changed'}})).status,403);
    }
    calls.length=0;
    const response=await handleTrainingTool('training_status',{run_id:run},
      {env:f.env,owner:f.owner,isConfigured:()=>true,delegate});
    assert.equal(response.machine_state.state,'completed_gpu_unverified');
    assert.equal(response.machine_state.gpu_used,null);
    assert.equal(response.machine_state.cleanup_state,'unknown');
    if (!push) assert.deepEqual(response.next_allowed_actions,[]);
    assert.deepEqual(calls,push?[]:['training_status']);
    const stored=f.sql.prepare('SELECT provider_result_json,cleanup_confirmed_at FROM training_plans WHERE id=?').get(run);
    assert.equal(JSON.parse(stored.provider_result_json).report_sha256,receipt.report_sha256);
    assert.equal(stored.cleanup_confirmed_at,null);
    const replay=await handleTrainingTool('training_status',{run_id:run},
      {env:f.env,owner:f.owner,isConfigured:()=>true,delegate:async()=>assert.fail('saved result must not incur another adapter read')});
    assert.deepEqual(replay.machine_state.hf_tensor_observation,receipt.tensor_observation);
    assert.match(replay.human_summary,/CUDA行列積を2回/);
    const summary=(await handleTrainingTool('training_list',{},
      {env:f.env,owner:f.owner,isConfigured:()=>true,delegate:async()=>assert.fail('history must remain local')}))
      .machine_state.runs.find(r=>r.run_id===run);
    assert.equal(summary.state,replay.machine_state.state);
    assert.equal(summary.cleanup_state,'unknown');
    assert.deepEqual(summary.gpu_observation,{kind:'synchronized_cuda_matmuls',count:2,whole_workload_verified:false});
    assert.doesNotMatch(JSON.stringify(summary),/saved_fingerprint|hf_revision|plan_fingerprint|report_sha256|space_revision/);
    assert.equal(replay.machine_state.state,'completed_gpu_unverified');
    assert.equal(replay.machine_state.cleanup_state,'unknown');
    assert.equal(f.sql.prepare('SELECT provider_result_json FROM training_plans WHERE id=?').get(run).provider_result_json,
      stored.provider_result_json);
    const releaseFields=['gpu-control/hf-released/v1',f.owner,run,fp,revision,receipt.report_sha256,6,2];
    const releaseMac=fields=>createHmac('sha256',key).update(fields.join('\n')).digest('hex');
    const reconcile=proof=>handleTrainingTool('training_status',{run_id:run,reconcile_hf_cleanup:true},
      {env:settings,owner:f.owner,isConfigured:()=>true,delegate:async(_env,who,name,args)=>{
        assert.equal(who,f.owner);
        assert.equal(name,'training_status');
        assert.deepEqual(args.owner_hf_result_request,{});
        assert.equal(args.run_id,run);
        return {...receipt,release_proof:proof};
      }});
    for (let i=0;i<releaseFields.length;i++) {
      const altered=[...releaseFields];
      altered[i]=String(altered[i])+'0';
      const invalid=await reconcile(releaseMac(altered));
      assert.equal(invalid.blocking_reason,'HF_RELEASE_UNCONFIRMED');
      assert.equal(invalid.machine_state.cleanup_state,'unknown');
      assert.deepEqual(invalid.machine_state.metrics, replay.machine_state.metrics);
    }
    const proof=releaseMac(releaseFields);
    f.sql.prepare('UPDATE owner_hf_execution_claims SET space_revision=? WHERE plan_id=?').run('9'.repeat(40),run);
    assert.equal((await reconcile(proof)).machine_state.cleanup_state,'unknown');
    f.sql.prepare('UPDATE owner_hf_execution_claims SET space_revision=? WHERE plan_id=?').run(revision,run);
    const confirmed=await reconcile(proof);
    assert.equal(confirmed.machine_state.cleanup_state,'confirmed');
    assert.match(confirmed.human_summary,/解放と一時ファイル/);
    assert.equal(confirmed.machine_state.gpu_used,null);
    assert.equal(JSON.stringify(confirmed).includes(proof),false);
    assert.equal(f.sql.prepare('SELECT provider_result_json FROM training_plans WHERE id=?').get(run).provider_result_json,
      stored.provider_result_json);
    const replayCleanup=await handleTrainingTool('training_status',{run_id:run,reconcile_hf_cleanup:true},
      {env:settings,owner:f.owner,isConfigured:()=>true,delegate:async()=>assert.fail('already confirmed')});
    assert.equal(replayCleanup.machine_state.cleanup_state,'confirmed');
    const history=await handleTrainingTool('training_list',{}, {env:settings,owner:f.owner,isConfigured:()=>true});
    assert.equal(history.machine_state.runs.find(x=>x.run_id===run)?.cleanup_state,'confirmed');
    const cancelled=await handleTrainingTool('training_cancel',{run_id:run},
      {env:f.env,owner:f.owner,isConfigured:()=>true,delegate:async()=>assert.fail('must not invoke provider')});
    assert.equal(cancelled.blocking_reason,'PROVIDER_CANCEL_UNSUPPORTED');
  } finally {f.close();}
});

test('a corrupted HF plan cannot be routed as a different provider or execution kind', async()=>{
  for (const change of [{provider:'modal'},{provider:'modal',execution_kind:'map_training'}]) {
    const f=await fixture({task:'evaluate'}),calls=[];
    try {
      const prepared=await prepareTrainingPlan(f.env,f.owner,{provider:'huggingface_space',registration_id:f.plan.registration_id,
        idempotency_key:'hf-tamper-check'},async()=>null,()=>true);
      f.sql.prepare('UPDATE training_plans SET dispatch_claimed_at=1,plan_json=? WHERE id=?')
        .run(JSON.stringify({...prepared.approved_plan,...change}),prepared.machine_state.run_id);
      await assert.rejects(handleTrainingTool('training_status',{run_id:prepared.machine_state.run_id},
        {env:f.env,owner:f.owner,isConfigured:()=>true,delegate:async (...args)=>calls.push(args)}),/TRAINING_PLAN_INVALID/);
      assert.deepEqual(calls,[]);
    } finally {f.close();}
  }
});

test('ZeroGPU plan pins an owned cleanup-confirmed checkpoint without starting evaluation', async()=>{
  const f=await fixture({task:'evaluate'});
  try {
    const checkpoint={filename:'checkpoint.pt',size_bytes:1234,sha256:'f'.repeat(64)};
    f.sql.prepare('UPDATE training_plans SET dispatch_claimed_at=1,cleanup_confirmed_at=10,provider_result_json=? WHERE id=?')
      .run(JSON.stringify({state:'completed_gpu_unverified',gpu_used:null,exit_code:0,checkpoint}),f.runId);
    const input={provider:'huggingface_space',registration_id:f.plan.registration_id,source_run_id:f.runId,idempotency_key:'hf-checkpoint'};
    assert.equal(validTrainingToolArguments('training_preview',(({idempotency_key,...x})=>x)(input),f.env),true);
    assert.equal(validTrainingToolArguments('training_preview',{provider:'kaggle',registration_id:f.plan.registration_id,source_run_id:f.runId},f.env),false);
    const first=await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true);
    assert.deepEqual(first.approved_plan.checkpoint_source,{run_id:f.runId,provider:'kaggle',plan_fingerprint:f.fingerprint,
      source_commit:f.plan.commit,size_bytes:1234,sha256:'f'.repeat(64)});
    assert.equal(first.approved_plan.checkpoint_source_cleanup,'confirmed');
    assert.equal(first.machine_state.executable,false);
    assert.equal((await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true)).machine_state.run_id,first.machine_state.run_id);
    const modalPlan={...f.plan,provider:'modal'}, modalJson=JSON.stringify(modalPlan);
    const modalFingerprint=await sha256Hex(JSON.stringify([f.owner,modalJson]));
    f.sql.prepare('UPDATE training_plans SET fingerprint=?,plan_json=?,provider_result_json=? WHERE id=?')
      .run(modalFingerprint,modalJson,JSON.stringify({state:'succeeded',checkpoint}),f.runId);
    const modal=await prepareTrainingPlan(f.env,f.owner,{...input,idempotency_key:'hf-modal-source'},async()=>null,()=>true);
    assert.equal(modal.approved_plan.checkpoint_source.provider,'modal');
    assert.equal(modal.approved_plan.checkpoint_source.plan_fingerprint,modalFingerprint);
    f.sql.prepare('UPDATE training_plans SET provider_result_json=? WHERE id=?')
      .run(JSON.stringify({state:'succeeded',checkpoint:{...checkpoint,sha256:'invalid'}}),f.runId);
    await assert.rejects(prepareTrainingPlan(f.env,f.owner,{...input,idempotency_key:'bad-checkpoint'},async()=>null,()=>true),/CHECKPOINT_SOURCE_NOT_READY/);
    f.sql.prepare('UPDATE training_plans SET provider_result_json=?,fingerprint=? WHERE id=?')
      .run(JSON.stringify({state:'succeeded',checkpoint}),'0'.repeat(64),f.runId);
    await assert.rejects(prepareTrainingPlan(f.env,f.owner,{...input,idempotency_key:'bad-fingerprint'},async()=>null,()=>true),/CHECKPOINT_SOURCE_NOT_READY/);
    f.sql.prepare('UPDATE training_plans SET fingerprint=? WHERE id=?').run(modalFingerprint,f.runId);
    f.sql.prepare('UPDATE training_plans SET cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    await assert.rejects(prepareTrainingPlan(f.env,f.owner,{...input,idempotency_key:'no-cleanup'},async()=>null,()=>true),/CHECKPOINT_SOURCE_NOT_READY/);
    f.sql.prepare('UPDATE training_plans SET cleanup_confirmed_at=10,owner_id=? WHERE id=?').run('other',f.runId);
    await assert.rejects(prepareTrainingPlan(f.env,f.owner,{...input,idempotency_key:'wrong-owner'},async()=>null,()=>true),/CHECKPOINT_SOURCE_NOT_FOUND/);
    assert.equal(f.sql.prepare('SELECT count(*) n FROM training_plans WHERE idempotency_key IN (?,?)').get('no-cleanup','wrong-owner').n,0);
  } finally {f.close();}
});

test('ZeroGPU preparation can pin an exact verified export without starting any provider', async()=>{
  const f=await fixture({task:'evaluate'});
  try {
    f.sql.exec(readFileSync(new URL('../drizzle/0064_owner_kaggle_checkpoint_exports.sql',import.meta.url),'utf8'));
    f.sql.exec(readFileSync(new URL('../drizzle/0065_owner_kaggle_export_sender.sql',import.meta.url),'utf8'));
    f.sql.prepare('UPDATE training_plans SET dispatch_claimed_at=1,cleanup_confirmed_at=NULL,provider_result_json=NULL WHERE id=?').run(f.runId);
    const repo='example/private',digest='f'.repeat(64),size=70000000;
    const binding=await sha256Hex(canonicalJson(['kaggle-checkpoint-export-v1',f.owner,f.runId,f.fingerprint,f.plan.commit,repo,digest,size]));
    f.sql.prepare('INSERT INTO modal_compute_budget_reservations VALUES(?,?,?,?,?,?)')
      .run('d'.repeat(32),'owner_selected_training',f.fingerprint,'2026-12',1,1);
    const receipt={service:'huggingface_hub',repo_id:repo,repo_type:'model',path_in_repo:`runs/${f.runId}/checkpoint.pt`,
      revision:'a'.repeat(40),sha256:digest,size_bytes:size,run_id:f.runId,source_sha:f.plan.commit,private:true};
    f.sql.prepare(`INSERT INTO owner_kaggle_checkpoint_exports(plan_id,owner_id,fingerprint,binding_sha256,source_sha,
      checkpoint_sha256,checkpoint_size,repo_id,reservation_id,state,receipt_json,created_at,updated_at,
      sandbox_intent_at,sandbox_id,sandbox_stopped_at) VALUES(?,?,?,?,?,?,?,?,?,'completed',?,?,?,?,?,?)`)
      .run(f.runId,f.owner,f.fingerprint,binding,f.plan.commit,digest,size,repo,'d'.repeat(32),JSON.stringify(receipt),1,2,1,'sb-Abcdefgh1234',2);
    const input={provider:'huggingface_space',registration_id:f.plan.registration_id,source_run_id:f.runId,idempotency_key:'hf-export'};
    await assert.rejects(prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true),/CHECKPOINT_SOURCE_NOT_READY/);
    f.env.OWNER_KAGGLE_EXPORT_READ_ENABLED='true';
    const prepared=await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true);
    assert.deepEqual(prepared.approved_plan.checkpoint_source,{run_id:f.runId,provider:'kaggle',plan_fingerprint:f.fingerprint,
      source_commit:f.plan.commit,size_bytes:size,sha256:digest});
    assert.equal(prepared.approved_plan.checkpoint_source_cleanup,'unknown');
    assert.equal(prepared.machine_state.executable,false);
    assert.equal(f.sql.prepare('SELECT cleanup_confirmed_at FROM training_plans WHERE id=?').get(f.runId).cleanup_confirmed_at,null);
  } finally {f.close();}
});

test('ZeroGPU refuses training and nonzero GPU spend without saving a plan', async()=>{
  const f=await fixture();
  try {
    const result=await prepareTrainingPlan(f.env,f.owner,{provider:'huggingface_space',registration_id:f.plan.registration_id,
      idempotency_key:'hf-training'},async()=>null,()=>true);
    assert.equal(result.blocking_reason,'ZERO_GPU_EVALUATION_ONLY');
    assert.equal(f.sql.prepare('SELECT count(*) n FROM training_plans WHERE idempotency_key=?').get('hf-training').n,0);
  } finally {f.close();}
  const evaluation=await fixture({task:'evaluate'});
  try {
    const result=await prepareTrainingPlan(evaluation.env,evaluation.owner,{provider:'huggingface_space',
      registration_id:evaluation.plan.registration_id,runtime_seconds:60,max_cost_microusd:1,
      idempotency_key:'hf-paid-forbidden'},async()=>null,()=>true);
    assert.equal(result.blocking_reason,'FREE_PROVIDER_PLAN_INVALID');
    assert.equal(evaluation.sql.prepare('SELECT count(*) n FROM training_plans WHERE idempotency_key=?').get('hf-paid-forbidden').n,0);
  } finally {evaluation.close();}
});

test('Kaggle prepare saves an owner-bound fixed plan without enabling execution', async()=>{
  const f=await fixture();
  try {
    delete f.env.OWNER_KAGGLE_RELEASE_ENABLED;
    const input={provider:'kaggle',registration_id:f.plan.registration_id,idempotency_key:'draft-one'};
    const result=await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true);
    assert.equal(result.machine_state.state,'prepared');
    assert.equal(result.machine_state.executable,false);
    assert.equal(result.machine_state.dataset_limit.max_source_and_wheel_bytes,64*1024*1024);
    assert.equal(result.machine_state.dataset_limit.actual_size,'unknown_until_cpu_staging');
    assert.equal(result.machine_state.result_collection_reserve_seconds,60);
    assert.equal(result.machine_state.setup_and_execution_max_seconds,240);
    assert.match(result.human_summary,/64 MiB/);
    assert.ok(!result.next_allowed_actions.includes('training_submit'));
    assert.equal(result.approved_plan.commit,f.plan.commit);
    assert.equal(result.approved_plan.provider_max_cost_microusd,0);
    assert.equal(result.approved_plan.paid_fallback_allowed,false);
    assert.equal(result.approved_plan.staging_max_cost_microusd,100000);
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
    const repeated=await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true);
    assert.equal(repeated.machine_state.run_id,result.machine_state.run_id);
    const status=await trainingPlanState(f.env,f.owner,result.machine_state.run_id,false,()=>true);
    assert.equal(status.blocking_reason,'OWNER_SELECTED_PROVIDER_NOT_READY');
    assert.ok(!status.next_allowed_actions.includes('training_submit'));
    await assert.rejects(prepareTrainingPlan(f.env,'other',input,async()=>null,()=>true),/TRAINING_REGISTRATION_NOT_FOUND/);
  } finally { f.close(); }
});

test('configured Kaggle plan exposes a submit preflight without claiming provider readiness', async()=>{
  const f=await fixture();
  try {
    const result=await prepareTrainingPlan(f.env,f.owner,{provider:'kaggle',registration_id:f.plan.registration_id,
      idempotency_key:'configured-kaggle'},async()=>null,()=>true);
    assert.equal(result.machine_state.executable,false);
    assert.equal(result.machine_state.provider_readiness,'unverified');
    assert.equal(result.machine_state.submission_preflight_available,true);
    assert.ok(result.next_allowed_actions.includes('training_submit'));
    const status=await trainingPlanState(f.env,f.owner,result.machine_state.run_id,false,()=>true);
    assert.ok(status.next_allowed_actions.includes('training_submit'));
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
    delete f.env.OWNER_KAGGLE_RELEASE_ENABLED;
    const closed=await trainingPlanState(f.env,f.owner,result.machine_state.run_id,false,()=>true);
    assert.ok(!closed.next_allowed_actions.includes('training_submit'));
  } finally {f.close();}
});

test('removing Kaggle release gate prevents submit before any provider call', async()=>{
  const f=await fixture();
  try {
    delete f.env.OWNER_KAGGLE_RELEASE_ENABLED;
    const result=await submitTrainingPlan(f.env,f.owner,args(f),async()=>assert.fail('provider must not be called'),
      ()=>true,async()=>assert.fail('source token must not be fetched'));
    assert.equal(result.blocking_reason,'OWNER_KAGGLE_ADMISSION_DISABLED');
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
  } finally {f.close();}
});

test('Kaggle prepare fails closed when staging quote or free policy is unavailable', async()=>{
  for (const missing of ['quote','free']) {
    const f=await fixture();
    try {
      if(missing==='quote') delete f.env.OWNER_KAGGLE_STAGE_IMAGE_ID;
      else f.sql.prepare("UPDATE provider_free_policies SET paid_fallback_allowed=1 WHERE provider='kaggle'").run();
      const result=await prepareTrainingPlan(f.env,f.owner,{provider:'kaggle',registration_id:f.plan.registration_id,
        idempotency_key:'draft-fail'},async()=>null,()=>true);
      assert.equal(result.status,'blocked');
      assert.equal(result.blocking_reason,'OWNER_SELECTED_PROVIDER_NOT_READY');
      assert.equal(f.sql.prepare('SELECT count(*) n FROM training_plans WHERE idempotency_key=?').get('draft-fail').n,0);
    } finally { f.close(); }
  }
});

test('owner Kaggle submission reserves CPU budget once and forwards only the approved source', async()=>{
  const f=await fixture(), calls=[];
  try {
    const delegate=async (_env,owner,tool,input)=>{calls.push({owner,tool,input});
      return tool==='experiment_capabilities'?{machine_state:{owner_kaggle_stage:f.readiness}}:{state:'staging'};};
    const result=await submitTrainingPlan(f.env,f.owner,args(f),delegate,()=>true,async()=> 'source-token-private-0123456789');
    assert.equal(result.machine_state.state,'staging');
    assert.deepEqual(calls.map(x=>x.tool),['experiment_capabilities','training_submit']);
    assert.equal(calls[1].input.plan.commit,f.plan.commit);
    assert.equal(calls[1].input.authorization.authorized_by,f.owner);
    assert.equal(calls[1].input.source_token,'source-token-private-0123456789');
    assert.equal(f.sql.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?').get(f.runId).reserved_microusd,100000);
    assert.equal(f.sql.prepare('SELECT admission_enabled FROM modal_gpu_admission_policy').get().admission_enabled,0);
    const auth=f.sql.prepare('SELECT consumed_at FROM training_authorizations WHERE plan_id=?').get(f.runId);
    assert.ok(auth.consumed_at);
    assert.equal(JSON.stringify(auth).includes('source-token-private-0123456789'),false);
  } finally {f.close();}
});

test('Kaggle broad temporary role requires explicit matching isolation evidence', async()=>{
  for (const mode of ['allowed', 'site-disabled', 'unverified', 'wrong-mode']) {
    const f=await fixture(), calls=[];
    try {
      f.env.OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED = mode === 'site-disabled' ? 'false' : 'true';
      Object.assign(f.readiness, {personal_dataset_scopes_verified:false, personal_kernel_scopes_verified:false,
        credential_mode:mode === 'wrong-mode' ? 'other' : 'trusted_ephemeral_admin',
        trusted_ephemeral_admin_verified:mode !== 'unverified'});
      const result=await submitTrainingPlan(f.env,f.owner,args(f),async (_env,_owner,tool)=>{
        calls.push(tool);
        return tool === 'experiment_capabilities' ? {machine_state:{owner_kaggle_stage:f.readiness}} : {state:'staging'};
      },()=>true,async()=>null);
      if (mode === 'allowed') {
        assert.equal(result.machine_state.state,'staging');
        assert.deepEqual(calls,['experiment_capabilities','training_submit']);
      } else {
        assert.equal(result.blocking_reason,'OWNER_KAGGLE_READINESS_UNAVAILABLE',mode);
        assert.deepEqual(calls,['experiment_capabilities']);
        assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
      }
    } finally { f.close(); }
  }
});

test('prepared Kaggle plan can reach one bound staging dispatch after preflight', async()=>{
  const f=await fixture(), calls=[];
  try {
    const prepared=await prepareTrainingPlan(f.env,f.owner,{provider:'kaggle',registration_id:f.plan.registration_id,
      idempotency_key:'end-to-end-preflight'},async()=>null,()=>true);
    assert.equal(prepared.machine_state.executable,false);
    assert.equal(prepared.machine_state.submission_preflight_available,true);
    assert.equal(prepared.blocking_reason,null);
    assert.ok(prepared.next_allowed_actions.includes('training_submit'));
    const input={run_id:prepared.machine_state.run_id,plan_fingerprint:prepared.machine_state.plan_fingerprint,
      approved_plan:prepared.approved_plan};
    const delegate=async (_env,owner,tool,request)=>{
      calls.push(tool);assert.equal(owner,f.owner);
      if(tool==='experiment_capabilities') return {machine_state:{owner_kaggle_stage:f.readiness}};
      assert.equal(tool,'training_submit');assert.equal(request.plan.run_id,input.run_id);
      assert.equal(request.authorization.plan_fingerprint,input.plan_fingerprint);
      return {state:'staging'};
    };
    const result=await submitTrainingPlan(f.env,f.owner,input,delegate,()=>true,async()=>null);
    assert.equal(result.machine_state.state,'staging');
    assert.deepEqual(calls,['experiment_capabilities','training_submit']);
    const replay=await submitTrainingPlan(f.env,f.owner,input,delegate,()=>true,async()=>null);
    assert.ok(['staging','dispatching'].includes(replay.machine_state.state));
    assert.deepEqual(calls,['experiment_capabilities','training_submit']);
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations WHERE run_id=?').get(input.run_id).n,1);
  } finally {f.close();}
});

test('plan-selected runtime packages stay bound across prepare and the one-shot staging dispatch', async()=>{
  const f=await fixture(), calls=[];
  try {
    const args={provider:'kaggle',registration_id:f.plan.registration_id,
      kaggle_runtime_package_names:['torch'],idempotency_key:'runtime-plan-binding'};
    assert.equal(validTrainingToolArguments('training_prepare',args,f.env),true);
    const prepared=await prepareTrainingPlan(f.env,f.owner,args,async()=>null,()=>true);
    assert.deepEqual(prepared.approved_plan.kaggle_runtime_package_names,['torch']);
    assert.deepEqual(prepared.approved_plan.kaggle_runtime_packages,{torch:'2.0.0'});
    const submit={run_id:prepared.machine_state.run_id,plan_fingerprint:prepared.machine_state.plan_fingerprint,
      approved_plan:prepared.approved_plan};
    assert.equal(validTrainingToolArguments('training_submit',submit,f.env),true);
    const response=await submitTrainingPlan(f.env,f.owner,submit,async (_env,_owner,tool,input)=>{
      calls.push(tool);
      if (tool==='experiment_capabilities') return {machine_state:{owner_kaggle_stage:f.readiness}};
      assert.deepEqual(input.plan.kaggle_runtime_package_names,['torch']);
      assert.deepEqual(input.plan.kaggle_runtime_packages,{torch:'2.0.0'});
      return {state:'staging'};
    },()=>true,async()=>null);
    assert.equal(response.machine_state.state,'staging');
    assert.deepEqual(calls,['experiment_capabilities','training_submit']);
    assert.equal(validTrainingToolArguments('training_preview',{provider:'huggingface_space',
      registration_id:f.plan.registration_id,kaggle_runtime_package_names:['torch']},f.env),false);
  } finally {f.close();}
});

test('owner can bind an explicit manifest and lock without changing the fixed repository', async()=>{
  const f=await fixture(), calls=[];
  try {
    const manifest={...f.plan.manifest,dependencies_lock:'.gpu-control/generated-requirements.lock',
      arguments:['--output','{output_dir}','--steps','3']};
    const lock=`torch==2.0.0 --hash=sha256:${'d'.repeat(64)}\n`;
    const input={provider:'kaggle',registration_id:f.plan.registration_id,
      experiment_manifest:manifest,dependency_lock_text:lock,kaggle_runtime_package_names:['torch'],
      idempotency_key:'owner-inline-plan'};
    assert.equal(validTrainingToolArguments('training_prepare',input,f.env),true);
    const prepared=await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true);
    assert.deepEqual(JSON.parse(prepared.approved_plan.experiment_overlay.manifest_json),manifest);
    assert.equal(prepared.approved_plan.experiment_overlay.lock_text,lock);
    assert.equal(prepared.approved_plan.commit,f.plan.commit);
    assert.deepEqual(prepared.approved_plan.kaggle_runtime_packages,{torch:'2.0.0'});
    assert.deepEqual(prepared.approved_plan.command,['python','train.py','--output','{output_dir}','--steps','3']);
    const submit={run_id:prepared.machine_state.run_id,plan_fingerprint:prepared.machine_state.plan_fingerprint,
      approved_plan:prepared.approved_plan};
    assert.equal(validTrainingToolArguments('training_submit',submit,f.env),true);
    const result=await submitTrainingPlan(f.env,f.owner,submit,async (_env,_owner,tool,request)=>{
      calls.push(tool);
      if (tool==='experiment_capabilities') return {machine_state:{owner_kaggle_stage:f.readiness}};
      assert.deepEqual(request.plan.experiment_overlay,prepared.approved_plan.experiment_overlay);
      assert.deepEqual(request.plan.command,prepared.approved_plan.command);
      return {state:'staging'};
    },()=>true,async()=>null);
    assert.equal(result.machine_state.state,'staging');
    assert.deepEqual(calls,['experiment_capabilities','training_submit']);
    const invalid=await prepareTrainingPlan(f.env,f.owner,{...input,idempotency_key:'inline-unsafe-lock',
      dependency_lock_text:'--extra-index-url https://example.com\n'},async()=>null,()=>true);
    assert.equal(invalid.blocking_reason,'TRAINING_EXPERIMENT_MANIFEST_INVALID');
  } finally {f.close();}
});

test('Kaggle source staging never starts when a downstream lane is unavailable', async()=>{
  for (const field of ['dataset_sender_ready','kernel_sender_ready','output_reader_ready',
    'OWNER_KAGGLE_DATASET_ADMISSION_ENABLED','OWNER_KAGGLE_KERNEL_ADMISSION_ENABLED','OWNER_KAGGLE_OUTPUT_READ_ENABLED']) {
    const f=await fixture(), calls=[];
    try {
      if (field.startsWith('OWNER_')) f.env[field]='false'; else f.readiness[field]=false;
      const result=await submitTrainingPlan(f.env,f.owner,args(f),async (_env,_owner,tool)=>{
        calls.push(tool);return {machine_state:{owner_kaggle_stage:f.readiness}};
      },()=>true,async()=>null);
      assert.equal(result.blocking_reason,'OWNER_KAGGLE_PIPELINE_NOT_READY',field);
      assert.ok(!calls.includes('training_submit'));
      assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
      assert.equal(f.sql.prepare('SELECT count(*) n FROM training_authorizations').get().n,0);
    } finally {f.close();}
  }
});

test('unknown quota, closed admission and different owner never allocate a stage', async()=>{
  for(const mode of ['quota','admission','owner']) {
    const f=await fixture(), sent=[];
    try {
      if(mode==='admission') f.env.OWNER_KAGGLE_ADMISSION_ENABLED='false';
      const delegate=async (_env,_owner,tool)=>{sent.push(tool);return {machine_state:{owner_kaggle_stage:{...f.readiness,free_quota_available:false}}};};
      if(mode==='owner') await assert.rejects(submitTrainingPlan(f.env,'other',args(f),delegate,()=>true,async()=>null),/RUN_NOT_FOUND/);
      else assert.equal((await submitTrainingPlan(f.env,f.owner,args(f),delegate,()=>true,async()=>null)).status,'blocked');
      assert.ok(!sent.includes('training_submit'));
      assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
    } finally {f.close();}
  }
});

test('ambiguous stage dispatch retains its budget and does not launch a second stage', async()=>{
  const f=await fixture(), sent=[];
  try {
    const delegate=async (_env,_owner,tool)=>{sent.push(tool);if(tool==='experiment_capabilities')return {machine_state:{owner_kaggle_stage:f.readiness}};throw Error('timeout');};
    const result=await submitTrainingPlan(f.env,f.owner,args(f),delegate,()=>true,async()=>null);
    assert.equal(result.machine_state.state,'uncertain');
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,1);
    await submitTrainingPlan(f.env,f.owner,args(f),delegate,()=>true,async()=>null);
    assert.deepEqual(sent,['experiment_capabilities','training_submit']);
  } finally {f.close();}
});

test('a prior owner run is surfaced for recovery without starting another stage or exposing another owner', async()=>{
  const f=await fixture(), sent=[];
  try {
    const previous='f'.repeat(32), other='0'.repeat(32);
    f.sql.prepare('INSERT INTO training_plans(id,owner_id,fingerprint,plan_json,expires_at,dispatch_claimed_at) VALUES(?,?,?,?,?,?)')
      .run(previous,f.owner,'1'.repeat(64),JSON.stringify({max_cost_microusd:100000}),f.plan.quote_expires_at,1);
    f.sql.prepare('INSERT INTO training_plans(id,owner_id,fingerprint,plan_json,expires_at,dispatch_claimed_at) VALUES(?,?,?,?,?,?)')
      .run(other,'other','2'.repeat(64),JSON.stringify({max_cost_microusd:100000}),f.plan.quote_expires_at,0);
    const delegate=async (_env,_owner,tool)=>{sent.push(tool);return {machine_state:{owner_kaggle_stage:f.readiness}};};
    const result=await submitTrainingPlan(f.env,f.owner,args(f),delegate,()=>true,async()=>null);
    assert.equal(result.blocking_reason,'TRAINING_DISPATCH_NOT_RESERVED');
    assert.equal(result.machine_state.possible_previous_run_id,previous);
    assert.equal(result.machine_state.run_id,f.runId);
    assert.deepEqual(result.next_allowed_actions,['training_list','training_status']);
    assert.match(result.human_summary,/保存済み.*履歴/);
    assert.deepEqual(sent,['experiment_capabilities']);
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
    assert.equal(f.sql.prepare('SELECT dispatch_claimed_at FROM training_plans WHERE id=?').get(f.runId).dispatch_claimed_at,null);
  } finally {f.close();}
});

test('modified source, stage image, paid fallback or low budget cannot reserve resources', async()=>{
  for(const [key,value] of [['commit','9'.repeat(40)],['image_digest','im-OtherImage12345'],
    ['paid_fallback_allowed',true],['max_cost_microusd',1],['command',['python','other.py']]]) {
    const f=await fixture(), sent=[];
    try {
      const changed={...f.plan,[key]:value}, text=JSON.stringify(changed);
      f.fingerprint=await sha256Hex(JSON.stringify([f.owner,text])); f.plan=changed;
      f.sql.prepare('UPDATE training_plans SET plan_json=?,fingerprint=? WHERE id=?').run(text,f.fingerprint,f.runId);
      const result=await submitTrainingPlan(f.env,f.owner,args(f),async (_env,_owner,tool)=>{
        sent.push(tool);return {machine_state:{owner_kaggle_stage:f.readiness}};
      },()=>true,async()=>null);
      assert.equal(result.status,'blocked',key);
      assert.ok(!sent.includes('training_submit'),key);
      assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0,key);
    } finally { f.close(); }
  }
});


test('unavailable readiness cannot repeatedly invoke billable control functions', async()=>{
  const f=await fixture(), sent=[];
  try {
    const delegate=async (_env,_owner,tool)=>{sent.push(tool);return {machine_state:{owner_kaggle_stage:{...f.readiness,free_quota_available:false}}};};
    assert.equal((await submitTrainingPlan(f.env,f.owner,args(f),delegate,()=>true,async()=>null)).status,'blocked');
    assert.equal((await submitTrainingPlan(f.env,f.owner,args(f),delegate,()=>true,async()=>null)).status,'blocked');
    assert.deepEqual(sent,['experiment_capabilities']);
    assert.equal(f.sql.prepare('SELECT call_count FROM owner_kaggle_status_limits').get().call_count,1);
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
  } finally {f.close();}
});


test('invalid repository token is rejected before reservation or adapter calls', async()=>{
  const f=await fixture(), sent=[];
  try {
    const result=await submitTrainingPlan(f.env,f.owner,args(f),async (_env,_owner,tool)=>{sent.push(tool);},()=>true,async()=> 'bad');
    assert.equal(result.blocking_reason,'TRAINING_SOURCE_TOKEN_INVALID');
    assert.deepEqual(sent,[]);
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
  } finally {f.close();}
});

test('user GPU quota does not substitute for exact personal identity, scopes, or stage image', async()=>{
  for(const field of ['personal_namespace_verified','personal_dataset_scopes_verified','personal_kernel_scopes_verified','stage_image_digest']) {
    const f=await fixture(), sent=[];
    try {
      const readiness={...f.readiness,[field]:field==='stage_image_digest'?null:false,account_authorized:true};
      const result=await submitTrainingPlan(f.env,f.owner,args(f),async (_env,_owner,tool)=>{
        sent.push(tool);return {machine_state:{owner_kaggle_stage:readiness}};
      },()=>true,async()=>null);
      assert.equal(result.blocking_reason,'OWNER_KAGGLE_READINESS_UNAVAILABLE');
      assert.deepEqual(sent,['experiment_capabilities']);
      assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
    } finally {f.close();}
  }
});


test('pre-create image rejection closes the run and releases its staging reservation', async()=>{
  const f=await fixture(), sent=[];
  try {
    const delegate=async (_env,_owner,tool)=>{sent.push(tool);return tool==='experiment_capabilities'
      ? {machine_state:{owner_kaggle_stage:f.readiness}} : {state:'blocked',reason:'OWNER_KAGGLE_STAGE_IMAGE_MISMATCH'};};
    const result=await submitTrainingPlan(f.env,f.owner,args(f),delegate,()=>true,async()=>null);
    assert.equal(result.blocking_reason,'OWNER_KAGGLE_STAGE_IMAGE_MISMATCH');
    assert.equal(f.sql.prepare('SELECT dispatch_rejection FROM training_plans WHERE id=?').get(f.runId).dispatch_rejection,
      'OWNER_KAGGLE_STAGE_IMAGE_MISMATCH');
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
    assert.deepEqual(sent,['experiment_capabilities','training_submit']);
  } finally {f.close();}
});


test('image rejection cannot release a reservation after a provider claim', async()=>{
  const f=await fixture();
  try {
    const delegate=async (_env,_owner,tool)=>{
      if(tool==='experiment_capabilities') return {machine_state:{owner_kaggle_stage:f.readiness}};
      f.sql.prepare('INSERT INTO owner_provider_operation_claims VALUES(?,?,?,?,?,NULL)')
        .run(f.runId,f.owner,f.fingerprint,'kaggle_dataset_create','sending');
      return {state:'blocked',reason:'OWNER_KAGGLE_STAGE_IMAGE_MISMATCH'};
    };
    const result=await submitTrainingPlan(f.env,f.owner,args(f),delegate,()=>true,async()=>null);
    assert.equal(result.machine_state.state,'uncertain');
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,1);
    assert.equal(f.sql.prepare('SELECT dispatch_rejection FROM training_plans WHERE id=?').get(f.runId).dispatch_rejection,null);
  } finally {f.close();}
});

test('status recovers a lost pre-create image rejection and releases the reservation', async()=>{
  const f=await fixture();
  try {
    const submit=async (_env,_owner,tool)=>{
      if(tool==='experiment_capabilities') return {machine_state:{owner_kaggle_stage:f.readiness}};
      throw new Error('lost response');
    };
    assert.equal((await submitTrainingPlan(f.env,f.owner,args(f),submit,()=>true,async()=>null)).machine_state.state,'uncertain');
    f.sql.prepare('UPDATE owner_kaggle_status_limits SET last_checked_at=last_checked_at-10').run();
    const result=await handleTrainingTool('training_status',{run_id:f.runId},{env:f.env,owner:f.owner,isConfigured:()=>true,
      delegate:async()=>({state:'blocked',reason:'OWNER_KAGGLE_STAGE_IMAGE_MISMATCH'})});
    assert.equal(result.machine_state.state,'blocked');
    assert.equal(result.machine_state.cleanup_state,'not_required');
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
  } finally {f.close();}
});

test('pipeline readiness lost before dispatch releases reservation, including after response loss', async()=>{
  for (const loseResponse of [false,true]) {
    const f=await fixture();
    try {
      const delegate=async (_env,_owner,tool)=>{
        if(tool==='experiment_capabilities') return {machine_state:{owner_kaggle_stage:f.readiness}};
        if(loseResponse) throw new Error('lost response');
        return {state:'blocked',reason:'OWNER_KAGGLE_PIPELINE_NOT_READY'};
      };
      let result=await submitTrainingPlan(f.env,f.owner,args(f),delegate,()=>true,async()=>null);
      if (loseResponse) {
        assert.equal(result.machine_state.state,'uncertain');
        f.sql.prepare('UPDATE owner_kaggle_status_limits SET last_checked_at=last_checked_at-10').run();
        result=await handleTrainingTool('training_status',{run_id:f.runId},{env:f.env,owner:f.owner,isConfigured:()=>true,
          delegate:async()=>({state:'blocked',reason:'OWNER_KAGGLE_PIPELINE_NOT_READY'})});
        assert.equal(result.machine_state.state,'blocked');
      } else assert.equal(result.blocking_reason,'OWNER_KAGGLE_PIPELINE_NOT_READY');
      assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
      assert.equal(f.sql.prepare('SELECT dispatch_rejection FROM training_plans WHERE id=?').get(f.runId).dispatch_rejection,
        'OWNER_KAGGLE_PIPELINE_NOT_READY');
    } finally {f.close();}
  }
});

test('scratch failure is not reported as an unavailable Kaggle quota', async()=>{
  const f=await fixture(), sent=[];
  try {
    const result=await submitTrainingPlan(f.env,f.owner,args(f),async (_env,_owner,tool)=>{
      sent.push(tool);return {machine_state:{owner_kaggle_stage:{...f.readiness,scratch_state:'unavailable',
        quota_state:'unknown',free_quota_available:false}}};
    },()=>true,async()=>null);
    assert.equal(result.blocking_reason,'OWNER_KAGGLE_SCRATCH_UNAVAILABLE');
    assert.deepEqual(sent,['experiment_capabilities']);
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
  } finally {f.close();}
});

test('quota shortage and unavailable quota report distinct blockers without launching', async()=>{
  for(const [quotaState,expected] of [['insufficient','KAGGLE_GPU_QUOTA_INSUFFICIENT'],['unknown','KAGGLE_GPU_QUOTA_UNAVAILABLE']]) {
    const f=await fixture(), sent=[];
    try {
      const result=await submitTrainingPlan(f.env,f.owner,args(f),async (_env,_owner,tool)=>{
        sent.push(tool);return {machine_state:{owner_kaggle_stage:{...f.readiness,quota_state:quotaState,free_quota_available:false}}};
      },()=>true,async()=>null);
      assert.equal(result.blocking_reason,expected);
      assert.deepEqual(sent,['experiment_capabilities']);
      assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
    } finally {f.close();}
  }
});

test('Kaggle credential rate limiting is reported before any stage or reservation', async()=>{
  const f=await fixture(), sent=[];
  try {
    const result=await submitTrainingPlan(f.env,f.owner,args(f),async (_env,_owner,tool)=>{
      sent.push(tool);return {machine_state:{owner_kaggle_stage:{...f.readiness,quota_state:'unknown',
        credential_state:'rate_limited',credential_retry_after_seconds:120,credential_rate_limit_operation:'introspect',free_quota_available:false}}};
    },()=>true,async()=>null);
    assert.equal(result.blocking_reason,'KAGGLE_CREDENTIAL_RATE_LIMITED');
    assert.equal(result.machine_state.retry_after_seconds,120);
    assert.equal(result.machine_state.rate_limit_operation,'introspect');
    assert.deepEqual(sent,['experiment_capabilities']);
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
    assert.equal(f.sql.prepare('SELECT dispatch_claimed_at FROM training_plans WHERE id=?').get(f.runId).dispatch_claimed_at,null);
  } finally {f.close();}
});

test('Kaggle plan includes upload Sandbox estimate and rejects inadequate combined budget', async()=>{
  const f=await fixture();
  try {
    const input={provider:'kaggle',registration_id:f.plan.registration_id,idempotency_key:'total-budget'};
    const prepared=await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true);
    assert.equal(prepared.approved_plan.dataset_upload_runtime_seconds,60);
    assert.equal(prepared.approved_plan.kernel_push_runtime_seconds,60);
    assert.equal(prepared.approved_plan.estimated_total_sandbox_cost_microusd,Math.ceil(360000*720/3240));
    assert.match(prepared.human_summary,/制御関数・通信・保存/);
    // 75k covers stage+dataset (73,334) but not all three Sandboxes (80,000).
    f.env.OWNER_TRAINING_MAX_COST_MICROUSD='75000';
    const insufficient=await prepareTrainingPlan(f.env,f.owner,{...input,idempotency_key:'too-low'},async()=>null,()=>true);
    assert.equal(insufficient.status,'blocked');
    assert.equal(f.sql.prepare('SELECT count(*) n FROM training_plans WHERE idempotency_key=?').get('too-low').n,0);
  } finally { f.close(); }
});

test('Kaggle staging can reserve only part of the existing per-run ceiling for later export', async()=>{
  const f=await fixture();
  try {
    f.env.OWNER_TRAINING_MAX_COST_MICROUSD='200000';
    f.env.OWNER_KAGGLE_STAGE_MAX_MICROUSD='100000';
    const input={provider:'kaggle',registration_id:f.plan.registration_id,idempotency_key:'stage-share'};
    const prepared=await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true);
    assert.equal(prepared.approved_plan.max_cost_microusd,100000);
    assert.equal(prepared.approved_plan.staging_max_cost_microusd,100000);
    for (const value of ['0','invalid','200001','75000']) {
      f.env.OWNER_KAGGLE_STAGE_MAX_MICROUSD=value;
      const bad=await prepareTrainingPlan(f.env,f.owner,{...input,idempotency_key:`stage-invalid-${value}`},async()=>null,()=>true);
      assert.equal(bad.status,'blocked');
    }
    f.env.OWNER_KAGGLE_STAGE_MAX_MICROUSD='100000';
    f.env.OWNER_TRAINING_MAX_COST_MICROUSD='invalid';
    const invalidOverall=await prepareTrainingPlan(f.env,f.owner,
      {...input,idempotency_key:'stage-invalid-overall'},async()=>null,()=>true);
    assert.equal(invalidOverall.status,'blocked');
  } finally {f.close();}
});

test('verification-inclusive plans cannot start before the verification pipeline is connected', async()=>{
  const f=await fixture();
  try {
    const extended={...f.plan,dataset_verification_runtime_seconds:300,
      estimated_total_sandbox_cost_microusd:Math.ceil(360000*1020/3240)};
    const json=JSON.stringify(extended), fingerprint=await sha256Hex(JSON.stringify([f.owner,json]));
    f.sql.prepare('UPDATE training_plans SET plan_json=?,fingerprint=? WHERE id=?').run(json,fingerprint,f.runId);
    const result=await submitTrainingPlan(f.env,f.owner,{run_id:f.runId,plan_fingerprint:fingerprint,approved_plan:extended},
      async()=>assert.fail('provider must not be called'),()=>true,async()=>assert.fail('token must not be read'));
    assert.equal(result.blocking_reason,'OWNER_KAGGLE_VERIFIER_NOT_READY');
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
  } finally {f.close();}
});

test('large-input draft binds capacity and all Sandbox time without advertising submit', async()=>{
  const f=await fixture();
  try {
    f.env.OWNER_KAGGLE_LARGE_INPUT_DRAFT_ENABLED='true';
    f.env.OWNER_TRAINING_MAX_COST_MICROUSD='200000';
    const input={provider:'kaggle',registration_id:f.plan.registration_id,idempotency_key:'large-draft'};
    const prepared=await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true);
    assert.equal(prepared.approved_plan.dataset_source_wheel_bytes_limit,4*1024**3);
    assert.equal(prepared.approved_plan.dataset_upload_runtime_seconds,300);
    assert.equal(prepared.approved_plan.dataset_verification_runtime_seconds,300);
    assert.equal(prepared.approved_plan.estimated_total_sandbox_cost_microusd,Math.ceil(360000*1260/3240));
    assert.equal(prepared.machine_state.dataset_limit.max_source_and_wheel_bytes,4*1024**3);
    assert.equal(prepared.machine_state.submission_preflight_available,false);
    assert.equal(prepared.machine_state.executable,false);
    assert.ok(!prepared.next_allowed_actions.includes('training_submit'));
    const stored=f.sql.prepare('SELECT plan_json,fingerprint FROM training_plans WHERE id=?').get(prepared.machine_state.run_id);
    assert.equal(stored.fingerprint,await sha256Hex(JSON.stringify([f.owner,stored.plan_json])));
    assert.deepEqual(JSON.parse(stored.plan_json),prepared.approved_plan);
    const status=await handleTrainingTool('training_status',{run_id:prepared.machine_state.run_id},
      {env:f.env,owner:f.owner,isConfigured:()=>true,delegate:async()=>assert.fail('no provider call for prepared draft')});
    assert.equal(status.machine_state.submission_preflight_available,false);
    assert.ok(!status.next_allowed_actions.includes('training_submit'));
    assert.equal(status.blocking_reason,'OWNER_KAGGLE_VERIFIER_NOT_READY');
    const submitted=await submitTrainingPlan(f.env,f.owner,{run_id:prepared.machine_state.run_id,
      plan_fingerprint:stored.fingerprint,approved_plan:prepared.approved_plan},
      async()=>assert.fail('draft cannot contact provider'),()=>true,async()=>assert.fail('draft cannot read a token'));
    assert.equal(submitted.blocking_reason,'OWNER_KAGGLE_VERIFIER_NOT_READY');
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
    assert.match(prepared.human_summary,/4 GiB/);
    assert.match(prepared.human_summary,/大きなcheckpointは回収できない/);
    assert.match(prepared.human_summary,/保存等の料金は別/);
    f.env.OWNER_TRAINING_MAX_COST_MICROUSD='100000';
    const insufficient=await prepareTrainingPlan(f.env,f.owner,{...input,idempotency_key:'large-no-budget'},async()=>null,()=>true);
    assert.equal(insufficient.status,'blocked');
  } finally {f.close();}
});

test('large-input plan dispatches only after both Sites and adapter verifier readiness', async()=>{
  const f=await fixture();
  try {
    f.env.OWNER_KAGGLE_LARGE_INPUT_DRAFT_ENABLED='true';
    f.env.OWNER_TRAINING_MAX_COST_MICROUSD='200000';
    const prepared=await prepareTrainingPlan(f.env,f.owner,
      {provider:'kaggle',registration_id:f.plan.registration_id,idempotency_key:'large-preflight'},async()=>null,()=>true);
    const args={run_id:prepared.machine_state.run_id,plan_fingerprint:prepared.machine_state.plan_fingerprint,
      approved_plan:prepared.approved_plan};
    f.env.OWNER_KAGGLE_LARGE_INPUT_RELEASE_ENABLED='true';
    f.env.OWNER_KAGGLE_VERIFY_SENDER_ENABLED='true';
    f.env.OWNER_KAGGLE_STOPPED_FENCE_ENABLED='true';
    const visible=await prepareTrainingPlan(f.env,f.owner,
      {provider:'kaggle',registration_id:f.plan.registration_id,idempotency_key:'large-preflight'},async()=>null,()=>true);
    assert.equal(visible.machine_state.plan_fingerprint,args.plan_fingerprint);
    assert.equal(visible.machine_state.submission_preflight_available,true);
    assert.equal(visible.machine_state.executable,false);
    assert.ok(visible.next_allowed_actions.includes('training_submit'));
    let submits=0;
    const delegate=async (_env,_owner,tool)=>{
      if (tool==='experiment_capabilities') return {machine_state:{owner_kaggle_stage:{...f.readiness,verifier_sender_ready:false}}};
      submits++; return {state:'staging'};
    };
    const notReady=await submitTrainingPlan(f.env,f.owner,args,delegate,()=>true,async()=>null);
    assert.equal(notReady.blocking_reason,'OWNER_KAGGLE_PIPELINE_NOT_READY');
    assert.equal(submits,0);
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
    f.sql.prepare('DELETE FROM owner_kaggle_status_limits').run();
    f.sql.exec(`ALTER TABLE owner_provider_operation_claims ADD COLUMN binding_sha256 TEXT;
      ALTER TABLE owner_provider_operation_claims ADD COLUMN dataset_id TEXT;
      ALTER TABLE owner_provider_operation_claims ADD COLUMN dataset_version INTEGER;
      CREATE TABLE owner_kaggle_sandboxes(plan_id TEXT,owner_id TEXT,fingerprint TEXT,operation TEXT,binding_sha256 TEXT,sandbox_id TEXT,stopped_at INTEGER,not_created_at INTEGER);
      CREATE TABLE owner_kaggle_stage_stops(plan_id TEXT,owner_id TEXT,fingerprint TEXT,source_commit TEXT,observed_at INTEGER);
      CREATE TABLE owner_kaggle_dataset_verifications(plan_id TEXT,owner_id TEXT,fingerprint TEXT,binding_sha256 TEXT,dataset_id TEXT,dataset_version INTEGER,state TEXT,sandbox_id TEXT,sandbox_stopped_at INTEGER,verified_at INTEGER,not_created_at INTEGER);`);
    const ready=await submitTrainingPlan(f.env,f.owner,args,async (_env,_owner,tool,body)=>{
      if (tool==='experiment_capabilities') return {machine_state:{owner_kaggle_stage:{...f.readiness,verifier_sender_ready:true}}};
      assert.equal(tool,'training_submit'); assert.equal(body.plan.dataset_source_wheel_bytes_limit,4*1024**3);
      submits++;return {state:'staging'};
    },()=>true,async()=>null);
    assert.equal(ready.machine_state.state,'staging'); assert.equal(submits,1);
    assert.equal(f.sql.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?').get(args.run_id).reserved_microusd,200000);
  } finally {f.close();}
});

test('old Kaggle plan remains readable but cannot start under new budget conditions', async()=>{
  const f=await fixture();
  try {
    const legacy={...f.plan}; delete legacy.dataset_upload_runtime_seconds; delete legacy.estimated_total_sandbox_cost_microusd;
    const fingerprint=await sha256Hex(JSON.stringify([f.owner,JSON.stringify(legacy)]));
    f.sql.prepare('UPDATE training_plans SET plan_json=?,fingerprint=? WHERE id=?').run(JSON.stringify(legacy),fingerprint,f.runId);
    const state=await trainingPlanState(f.env,f.owner,f.runId,false,()=>true);
    assert.equal(state.machine_state.run_id,f.runId);
    const submitted=await submitTrainingPlan(f.env,f.owner,{run_id:f.runId,plan_fingerprint:fingerprint,approved_plan:legacy},
      async()=>assert.fail('legacy plan must not contact a provider'),()=>true,async()=>null);
    assert.equal(submitted.blocking_reason,'OWNER_KAGGLE_PLAN_INVALID');
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
  } finally { f.close(); }
});

test('403 stops automatic polling and only links to the bound owner run', async()=>{
  const {kaggleReadDenied}=await import('./training_tools.js');
  const id='a'.repeat(32);
  const local={machine_state:{run_id:id,state:'uncertain'},next_allowed_actions:['training_status']};
  const r=kaggleReadDenied(local,'example',id);
  assert.equal(r.machine_state.provider_lookup_url,'https://www.kaggle.com/code/example/gc-run-'+id);
  assert.equal(r.machine_state.provider_dataset_code_url,'https://www.kaggle.com/datasets/example/gc-source-'+id+'/code');
  assert.deepEqual(r.machine_state.owner_recovery,{after:'owner_requests_recheck_after_access_restored',
    tool:'training_status',arguments:{run_id:id},result_destination:'requesting_chat'});
  assert.match(r.human_summary,/Your Work/);
  assert.equal(r.machine_state.cleanup_state,'unknown');
  assert.equal(r.machine_state.state,'uncertain');
  assert.equal(r.machine_state.resubmit_allowed,false);
  assert.equal(r.machine_state.automatic_retry_allowed,false);
  assert.deepEqual(r.next_allowed_actions,[]);
  for (const [owner,run] of [['example','b'.repeat(32)],['../bad',id],[null,id]]) {
    const state=kaggleReadDenied(local,owner,run).machine_state;
    assert.equal(state.provider_lookup_url,null);
    assert.equal(state.provider_dataset_code_url,null);
    assert.equal(state.owner_recovery,null);
  }
});

test('ZeroGPU binds the expected private Space revision and checks it independently before dispatch',async()=>{
  for (const changed of [true,false]) {
    const f=await fixture({task:'evaluate'});
    try {
      const revision='a'.repeat(40);
      const spec={provider:'huggingface_space',registration_id:f.plan.registration_id,
        expected_space_revision:revision,idempotency_key:'hf-space-pinned-test'};
      assert.equal(validTrainingToolArguments('training_prepare',spec,f.env),true);
      for (const bad of [{provider:'kaggle'},{expected_space_revision:'main'},{expected_space_revision:[revision]}])
        assert.equal(validTrainingToolArguments('training_prepare',{...spec,...bad},f.env),false);
      const prepared=await prepareTrainingPlan(f.env,f.owner,spec,async()=>null,()=>true);
      assert.equal(prepared.approved_plan.expected_space_revision,revision);
      await assert.rejects(prepareTrainingPlan(f.env,f.owner,{...spec,expected_space_revision:'c'.repeat(40)},
        async()=>null,()=>true),/IDEMPOTENCY_KEY_CONFLICT/);
      f.env.OWNER_HF_QUOTA_PREFLIGHT_ENABLED='true';
      const delegate=async (_env,owner,tool)=>{
        assert.equal(owner,f.owner);assert.equal(tool,'experiment_capabilities');
        return {machine_state:{owner_hf_readiness:{quota_state:'sufficient',
          quota_observation_only:true,execution_available:false,provider_cost_cap_verified:false,
          configured_account_match:true,isolation_verified:false,space_access:'verified',space_stage:'SLEEPING',
          zero_gpu_configured:true,space_revision:changed?'b'.repeat(40):revision}}};
      };
      const result=await submitTrainingPlan(f.env,f.owner,{run_id:prepared.machine_state.run_id,
        plan_fingerprint:prepared.machine_state.plan_fingerprint,approved_plan:prepared.approved_plan},delegate,()=>true);
      assert.equal(result.machine_state.space_revision_state,changed?'changed':'matched');
      assert.equal(result.blocking_reason,changed?'HF_SPACE_REVISION_CHANGED':'OWNER_SELECTED_PROVIDER_NOT_READY');
      assert.equal(result.machine_state.execution_available,false);
      assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
    } finally {f.close();}
  }
});

test('HF legacy client and explicit server pin share a plan without allowing target substitution',async()=>{
  const f=await fixture({task:'evaluate'});
  try {
    const pin='b'.repeat(40);
    const input={provider:'huggingface_space',registration_id:f.plan.registration_id,idempotency_key:'hf-legacy-pin'};
    f.env.OWNER_HF_EXPECTED_SPACE_REVISION=pin;
    const saved=await prepareTrainingPlan(f.env,f.owner,input,async()=>null,()=>true);
    assert.equal(saved.approved_plan.expected_space_revision,pin);
    assert.equal(saved.approved_plan.max_cost_microusd,0);
    assert.equal(saved.next_allowed_actions.includes('training_submit'),false);
    const same=await prepareTrainingPlan(f.env,f.owner,{...input,expected_space_revision:pin},async()=>null,()=>true);
    assert.equal(saved.machine_state.run_id,same.machine_state.run_id);
    for(const [configured,requested] of [[pin,'a'.repeat(40)],['main',undefined],[null,undefined]]) {
      f.env.OWNER_HF_EXPECTED_SPACE_REVISION=configured;
      const result=await prepareTrainingPlan(f.env,f.owner,{...input,expected_space_revision:requested,
        idempotency_key:'hf-pin-mismatch'},async()=>null,()=>true);
      assert.equal(result.blocking_reason,'HF_SPACE_REVISION_MISMATCH');
    }
    assert.equal(f.sql.prepare("SELECT COUNT(*) n FROM training_plans WHERE idempotency_key='hf-pin-mismatch'").get().n,0);
  } finally {f.close();}
});

for (const fault of ['cost','isolation','channel','lost','none','credit','overage','expired-credit','wrong-job','no-check','no-quota',
    'unsent','recovered','race','mismatch','live','missing-reservation']) test('owner ZeroGPU MCP preflight and single dispatch: '+fault,async()=>{
  const f=await fixture({task:'evaluate'});
  try {
    const revision='1'.repeat(40);
    const rejected=['unsent','recovered','race','mismatch','live','missing-reservation'].includes(fault);
    const covered=rejected||['credit','overage','expired-credit','wrong-job','no-check','no-quota'].includes(fault);
    if(covered) {
      f.sql.exec(readFileSync(new URL('../drizzle/0082_owner_hf_submit_preflight.sql',import.meta.url),'utf8'));
      f.sql.exec("INSERT INTO owner_hf_quota_limits VALUES('workspace',unixepoch(),unixepoch(),5)");
    }
    if(rejected) f.sql.exec(readFileSync(new URL('../drizzle/0078_owner_hf_execution_claims.sql',import.meta.url),'utf8'));
    if (covered) f.env.OWNER_HF_ADAPTER_COMMIT='d'.repeat(40);
    Object.assign(f.env,{OWNER_HF_RELEASE_ENABLED:'true',OWNER_HF_EXPECTED_SPACE_REVISION:revision,
      OWNER_HF_RESULT_READ_ENABLED:'true',OWNER_HF_CLAIM_ENABLED:'true',OWNER_HF_QUOTA_PREFLIGHT_ENABLED:'true',
      OWNER_HF_CLAIM_KEY_B64:Buffer.alloc(32,7).toString('base64')});
    const prepared=await prepareTrainingPlan(f.env,f.owner,{provider:'huggingface_space',
      registration_id:f.plan.registration_id,idempotency_key:'hf-preflight-'+fault},async()=>null,()=>true);
    assert.ok(prepared.next_allowed_actions.includes('training_submit'));
    assert.equal(prepared.machine_state.executable,false);
    assert.deepEqual(prepared.machine_state.execution_blockers,[]);
    const status=await trainingPlanState(f.env,f.owner,prepared.machine_state.run_id,false,()=>true);
    assert.ok(status.next_allowed_actions.includes('training_submit'));
    assert.equal(status.machine_state.submission_preflight_available,true);
    assert.equal(status.blocking_reason,null);
    if (fault==='credit') {
      const recheck=await resumePlan(f,prepared.machine_state.run_id);
      assert.deepEqual(recheck.approved_plan,prepared.approved_plan);
      assert.equal(recheck.machine_state.submission_preflight_available,true);
      assert.equal(f.sql.prepare('SELECT count(*) n FROM owner_hf_submit_preflights').get().n,0);
      assert.equal(f.sql.prepare('SELECT count(*) n FROM training_authorizations').get().n,0);
    }
    const plan=prepared.approved_plan;
    const input={run_id:prepared.machine_state.run_id,plan_fingerprint:prepared.machine_state.plan_fingerprint,approved_plan:plan};
    let sends=0;
    const delegate=async (_env,owner,tool,args)=>{
      assert.equal(owner,f.owner);
      if (covered) assert.equal(args.owner_hf_readiness,undefined);
      const readiness={
        receipt_channel:fault==='channel'?'unverified_reply':covered?'receiver_verified':'verified_empty_lookup',
        quota_state:fault==='no-quota'?'insufficient':'sufficient',quota_observation_only:true,execution_available:false,
        provider_cost_cap_verified:false,configured_account_match:true,isolation_verified:false,
        space_access:'verified',space_revision:revision,space_stage:'RUNNING',zero_gpu_configured:true};
      if(args.owner_hf_readiness) return {machine_state:{owner_hf_readiness:readiness}};
      if(args.owner_hf_release) return {status:'ok',machine_state:{
        ...(covered&&fault!=='no-check'?{owner_hf_readiness:readiness}:{}),owner_hf_release:{
        run_id:input.run_id,plan_fingerprint:input.plan_fingerprint,space_revision:revision,
        control_plane_sha:plan.control_plane_sha,image_digest:plan.image_digest,provider_cost_cap_microusd:0,
        staging_and_control_cap_microusd:covered?100000:fault==='cost'?1:0,prepaid_extension_disabled:true,
        ...(covered?{included_control:{adapter_commit:'d'.repeat(40),source:'modal_included_credit',workspace:'unjuno',
          no_automatic_top_up:true,additional_charge_cap_microusd:fault==='overage'?1:0,available_after_reservations_microusd:100000,
          run_id:fault==='wrong-job'?'f'.repeat(32):input.run_id,plan_fingerprint:input.plan_fingerprint,
          observed_at:Math.floor(Date.now()/1000),expires_at:Math.floor(Date.now()/1000)+(fault==='expired-credit'?30:300),
          covered_until:Math.floor(Date.now()/1000)+1000,evidence_sha256:'e'.repeat(64)}}:{}),
        isolation_verified:fault!=='isolation',recovery_verified:true,cleanup_supported:true,
        source_transport_verified:true,observed_at:Math.floor(Date.now()/1000)}}};
      sends++;
      assert.equal(tool,'training_submit');
      assert.deepEqual(args.approved_plan,{...plan,run_id:input.run_id});
      if (rejected && fault==='unsent') return {run_id:input.run_id,plan_fingerprint:input.plan_fingerprint,
        state:'not_sent',reason:'HF_SOURCE_PREPARATION_FAILED'};
      if(fault==='lost') throw new Error('timeout');
      return {run_id:input.run_id,plan_fingerprint:input.plan_fingerprint,state:'received'};
    };
    const submit=()=>submitTrainingPlan(f.env,f.owner,input,delegate,()=>true);
    const result=await submit();
    if (covered) {
      assert.equal(f.sql.prepare("SELECT call_count FROM owner_hf_quota_limits WHERE scope='workspace'").get().call_count,5);
      assert.equal(f.sql.prepare("SELECT count(*) n FROM owner_hf_submit_preflights").get().n,1);
    }
    if (fault==='no-check'||fault==='no-quota') {
      assert.equal(result.blocking_reason,fault==='no-check'?'HF_PREFLIGHT_UNAVAILABLE':'HF_FREE_QUOTA_UNAVAILABLE');
      assert.equal((await submit()).blocking_reason,'HF_SUBMIT_PREFLIGHT_UNAVAILABLE');
      assert.equal(sends,0);
      assert.equal(await getTrainingAuthorization(f.db,f.owner,input.run_id,input.plan_fingerprint),null);
      return;
    }
    if (rejected) {
      const run=input.run_id,fp=input.plan_fingerprint,now=Math.floor(Date.now()/1000);
      if (fault==='race') assert.equal(await claimOwnerHfExecution(f.db,f.owner,run,fp,revision,now),true);
      if (fault==='missing-reservation')
        f.sql.prepare('DELETE FROM modal_compute_budget_reservations WHERE run_id=?').run(run);
      if (fault==='unsent') assert.equal(result.blocking_reason,'HF_SOURCE_PREPARATION_FAILED');
      const realNow=Date.now;
      const inspect=()=>handleTrainingTool('training_status',{run_id:run},{env:f.env,owner:f.owner,isConfigured:()=>true,
        delegate:async (_env,_owner,tool)=>{
          assert.equal(tool,'training_status');
          return {state:'not_sent',run_id:run,plan_fingerprint:fault==='mismatch'?'1'.repeat(64):fp,
            reason:'HF_EXPIRED_BEFORE_SEND'};
        }});
      let saved;
      try {
        if (fault!=='live') Date.now=()=>(now+1200)*1000;
        saved=await inspect();
      } finally {Date.now=realNow;}
      if (!['unsent','recovered'].includes(fault)) {
        assert.equal(saved.machine_state.cleanup_state,'unknown');
        assert.equal(f.sql.prepare('SELECT dispatch_rejection FROM training_plans WHERE id=?').get(run).dispatch_rejection,null);
        return;
      }
      assert.equal(saved.blocking_reason,fault==='unsent'?'HF_SOURCE_PREPARATION_FAILED':'HF_EXPIRED_BEFORE_SEND');
      assert.equal(saved.machine_state.submitted,false);
      assert.equal(saved.machine_state.cleanup_state,'not_required');
      assert.equal(saved.machine_state.state,'blocked');
      assert.equal(saved.machine_state.staging_cleanup_state,fault==='unsent'?'confirmed':'unknown');
      assert.equal((await submit()).machine_state.state,'blocked');
      assert.equal(sends,1);
      assert.equal(f.sql.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?')
        .get(run).reserved_microusd,100000);
      const {listTrainingSources}=await import('./training_source.js');
      const list=(await listTrainingSources(f.db,f.owner,f.env)).machine_state.runs.find(r=>r.run_id===run);
      assert.equal(list.state,'blocked');
      assert.equal(list.cleanup_state,'not_required');
      f.sql.exec(`CREATE TABLE runs(id,state,owner_id,created_at,updated_at,completed_at,cleanup_state,result_json,
        result_artifact_id,lease_id,cleanup_receipt_json,plan_id);
        CREATE TABLE plans(id,workload,repository,source_sha,image_digest,provider);
        CREATE TABLE gateway_delegated_plans(id,state,owner_id,cancelled_at,submit_attempted_at,provider_state,
          provider_response_json,terminal_at,created_at,updated_at,workload,source_run_id,approved_plan_json,expires_at);`);
      const {listExperiments}=await import('./experiment_list.js');
      const experiments=(await listExperiments(f.env,f.owner,{state:'blocked'})).experiments;
      const item=experiments.find(x=>x.run_id===run);
      assert.equal(item?.state,list.state);
      assert.equal(item?.cleanup_state,list.cleanup_state);
      assert.equal(item?.submitted,false);
      assert.equal((await listExperiments(f.env,'other',{state:'blocked'})).experiments.length,0);
    } else if(['cost','isolation','channel','overage','expired-credit','wrong-job'].includes(fault)){
      assert.equal(result.blocking_reason,fault==='channel'?'HF_RECEIPT_CHANNEL_UNAVAILABLE':'HF_RELEASE_UNVERIFIED');
      assert.equal(sends,0);
      assert.equal(await getTrainingAuthorization(f.db,f.owner,input.run_id,input.plan_fingerprint),null);
    } else {
      assert.equal(result.machine_state.state,fault==='lost'?'uncertain':'submitted');
      await submit();
      assert.equal(sends,1);
      if(covered) assert.equal(f.sql.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?')
        .get(input.run_id).reserved_microusd,100000);
    }
  } finally {f.close();}
});

test('training history distinguishes files at one commit and never returns the private overlay',async()=>{
  const f=await fixture({task:'evaluate'});
  try {
    const list=async owner=>(await handleTrainingTool('training_list',{},{
      env:f.env,owner,delegate:async()=>assert.fail('history must be local'),isConfigured:()=>true})).machine_state;
    const insert=f.sql.prepare(`INSERT INTO training_plans
      (id,registration_id,owner_id,fingerprint,plan_json,expires_at,dispatch_claimed_at) VALUES(?,?,?,?,?,?,?)`);
    const paths=['examples/a.py','examples/b.py','../unsafe.py',null, {private_field:'private payload'},'x'.repeat(241)+'.py'];
    for(const [i,path] of paths.entries()){
      const id=String(i+1).padStart(32,'0');
      const plan={...f.plan,manifest:{...f.plan.manifest,entrypoint:path},experiment_overlay:{lock_text:'private payload'}};
      insert.run(id,f.plan.registration_id,f.owner,'d'.repeat(64),JSON.stringify(plan),Math.floor(Date.now()/1000)+600,i?i:null);
    }
    const {runs,prepared_plans}=await list(f.owner);
    assert.equal(prepared_plans.find(x=>x.entrypoint)?.entrypoint,paths[0]);
    assert.deepEqual(runs.filter(x=>x.entrypoint).map(x=>x.entrypoint),[paths[1]]);
    assert.doesNotMatch(JSON.stringify([runs,prepared_plans]),/history_entrypoint|unsafe|private payload|lock_text|plan_json/);
    const other=await list('other');
    assert.deepEqual([other.runs,other.prepared_plans],[[],[]]);
  }finally{f.close();}
});

async function independentFixture() {
  const f=await isolatedFixture();
  const registration='f'.repeat(32);
  const selection={previous:f.runId,repository:'owner/other',commit:'4'.repeat(40),
    entrypoint:'examples/eval.py',runtime_seconds:120,until:Math.floor(Date.now()/1000)+3600};
  f.sql.exec(`CREATE TABLE owner_kaggle_stage_stops(plan_id TEXT,owner_id TEXT,fingerprint TEXT,source_commit TEXT,observed_at INTEGER);
    CREATE TABLE owner_kaggle_dataset_verifications(plan_id TEXT,owner_id TEXT,fingerprint TEXT,binding_sha256 TEXT,
      dataset_id TEXT,dataset_version INTEGER,state TEXT,sandbox_id TEXT,sandbox_stopped_at INTEGER,verified_at INTEGER,not_created_at INTEGER);`);
  f.sql.prepare('INSERT INTO owner_kaggle_stage_stops VALUES(?,?,?,?,?)').run(f.runId,f.owner,f.fingerprint,f.plan.commit,100);
  f.sql.prepare('INSERT INTO training_registrations VALUES(?,?,?,?,?,?)').run(registration,f.owner,
    selection.repository,selection.commit,'owner_selected_python',102);
  f.env.OWNER_KAGGLE_INDEPENDENT_EVALUATION=JSON.stringify(selection);
  globalThis.fetch=async(url,options)=>{
    assert.equal(options?.method,'HEAD');
    return new Response(null,{status:new URL(url).pathname.endsWith('/eval.py')?200:404});
  };
  const input={registration_id:registration,provider:'kaggle',max_cost_microusd:0,runtime_seconds:120,
    experiment_manifest:evaluationManifest('kaggle',selection.entrypoint),dependency_lock_text:NO_WHEELS};
  const prepare=key=>prepareTrainingPlan(f.env,f.owner,{...input,idempotency_key:key},async()=>null,()=>true);
  const close=f.close;
  return {...f,input,selection,prepare,close};
}

test('independent Kaggle preflight and atomic claim keep the held training isolated and allow exactly one file',async()=>{
  const f=await independentFixture();
  try {
    const pending=await pendingKaggleSend(f.env,f.owner);
    assert.equal((await independentKaggleHint(f.env,f.owner,pending)).entrypoint,f.selection.entrypoint);
    const first=await f.prepare('test-exact-independent-eval-1');
    assert.ok(first.next_allowed_actions.includes('training_submit'),first.blocking_reason||first.human_summary);
    const run=first.machine_state.run_id;
    assert.ok((await trainingPlanState(f.env,f.owner,run,false,()=>true)).next_allowed_actions.includes('training_submit'));
    const second=await f.prepare('test-exact-independent-eval-2');
    const {plan_fingerprint:fp}=first.machine_state;
    const now=Math.floor(Date.now()/1000);
    const gate=await kagglePlanGate(f.env,f.owner,run,fp,first.approved_plan,now);
    assert.equal(gate.blocker,null);
    for(const id of [run,second.machine_state.run_id]){
      assert.ok(await authorizeTrainingMcpSubmit(f.db,f.owner,id,fp,f.plan.control_plane_sha,now));
    }
    const claim=async id=>claimTrainingDispatch(f.db,f.owner,id,fp,now,30000000,
      await getTrainingAuthorization(f.db,f.owner,id,fp),30000000,
      {...gate.isolation,kind:'owner_kaggle_stage',source:'owner_selected_training',requestedMicrousd:100000});
    const claims=await Promise.all([run,second.machine_state.run_id].map(claim));
    assert.equal(claims.filter(Boolean).length,1);
    const active=claims[0]?run:second.machine_state.run_id;
    const waiting=active===run?second.machine_state.run_id:run;
    f.sql.prepare('UPDATE training_plans SET cleanup_confirmed_at=? WHERE id=?').run(now+1,active);
    assert.equal(await independentKaggleHint(f.env,f.owner,pending),null);
    assert.equal((await trainingPlanState(f.env,f.owner,waiting,false,()=>true)).blocking_reason,'KAGGLE_PREVIOUS_SEND_UNCONFIRMED');
    assert.equal(Boolean(await claim(waiting)),false);
    assert.equal(f.sql.prepare('SELECT COUNT(*) AS n FROM modal_compute_budget_reservations').get().n,1);
    const original=f.sql.prepare('SELECT * FROM training_plans WHERE id=?').get(f.runId);
    assert.equal(original.cleanup_confirmed_at,null);
    assert.equal(original.dispatch_claimed_at,100);
    assert.equal((await pendingKaggleSend(f.env,f.owner)).details.possible_previous_run_id,f.runId);
  }finally{f.close();}
});

test('independent Kaggle submission goes through normal authorization and its own staging reservation',async()=>{
  const f=await independentFixture();
  try {
    const first=await f.prepare('one-owner-selected-exact-eval');
    const run=first.machine_state.run_id;
    const input={run_id:run,plan_fingerprint:first.machine_state.plan_fingerprint,approved_plan:first.approved_plan};
    const calls=[];
    const sent=await submitTrainingPlan(f.env,f.owner,input,async (_env,_owner,tool,body)=>{
      calls.push(tool);
      if(tool==='experiment_capabilities')return {machine_state:{owner_kaggle_stage:f.readiness}};
      assert.equal(body.plan.manifest.entrypoint,f.selection.entrypoint);
      assert.equal(body.plan.repository,f.selection.repository);
      return {state:'staging'};
    },()=>true,async()=>null);
    assert.equal(sent.machine_state.state,'staging',sent.blocking_reason||sent.human_summary);
    assert.deepEqual(calls,['experiment_capabilities','training_submit']);
    assert.ok(f.sql.prepare('SELECT consumed_at FROM training_authorizations WHERE plan_id=?').get(run).consumed_at);
    assert.equal(f.sql.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?').get(run).reserved_microusd,100000);
    assert.equal(f.sql.prepare('SELECT state FROM owner_provider_operation_claims WHERE plan_id=? AND operation=?').get(f.runId,'kaggle_kernel_push').state,'sending');
    const held=await f.request('training_list');
    assert.equal(held.machine_state.kaggle_recovery.run_id,f.runId);
    assert.equal(held.machine_state.kaggle_recovery.cleanup_state,'unknown');
  }finally{f.close();}
});

test('independent Kaggle exceptions reject unbound sources and missing evidence without delegation',async()=>{
  const f=await independentFixture();
  try {
    const saved=await f.prepare('independent-eval-ineligible');
    const run=saved.machine_state.run_id,plan=saved.approved_plan;
    const check=async (p=plan)=>{
      const mark=await sha256Hex(JSON.stringify([f.owner,JSON.stringify(p)]));
      f.sql.prepare('UPDATE training_plans SET plan_json=?,fingerprint=? WHERE id=?').run(JSON.stringify(p),mark,run);
      const g=await kagglePlanGate(f.env,f.owner,run,mark,p,Math.floor(Date.now()/1000));
      assert.equal(g.blocker?.reason,'KAGGLE_PREVIOUS_SEND_UNCONFIRMED');
      assert.equal(g.isolation,undefined);
    };
    for(const patch of [
      {previous:'2'.repeat(32)},{commit:'1'.repeat(40)},{entrypoint:'other.py'},{repository:'owner/somewhere'},
      {runtime_seconds:121},{until:1},{until:f.selection.until+86400},{extra:true}
    ]){
      f.env.OWNER_KAGGLE_INDEPENDENT_EVALUATION=JSON.stringify({...f.selection,...patch});
      await check();
    }
    f.env.OWNER_KAGGLE_INDEPENDENT_EVALUATION=JSON.stringify(f.selection);
    for(const patch of [{provider_max_cost_microusd:1},{paid_fallback_allowed:true},{gpu_count:2},
      {experiment_overlay:undefined},{lock_sha256:'b'.repeat(64)},{checkpoint_source:{run_id:f.runId}},
      {manifest:{...plan.manifest,arguments:['--more']}},{kaggle_runtime_package_names:['torch']},
      {dataset_verification_runtime_seconds:60}])await check({...plan,...patch});
    f.sql.prepare('UPDATE owner_kaggle_sandboxes SET stopped_at=NULL WHERE plan_id=?').run(f.runId);
    await check();
    const rejected=await submitTrainingPlan(f.env,f.owner,{run_id:run,plan_fingerprint:saved.machine_state.plan_fingerprint,
      approved_plan:plan},async()=>assert.fail('no delegation'),()=>true,async()=>assert.fail('no source token'));
    assert.equal(rejected.blocking_reason,'KAGGLE_PREVIOUS_SEND_UNCONFIRMED');
    assert.equal(f.sql.prepare('SELECT COUNT(*) AS n FROM training_authorizations').get().n,0);
  }finally{f.close();}
});

function validationStopFixture(f) {
  const run='6'.repeat(32),fp='6'.repeat(64),sandbox='sb-StoppedKernel123',image='im-PreviousImage88';
  const plan={...f.plan,repository:f.selection.repository,commit:'7'.repeat(40),image_digest:image,
    manifest:evaluationManifest('kaggle','examples/other.py')};
  f.sql.prepare(`INSERT INTO training_plans(id,owner_id,fingerprint,plan_json,dispatch_claimed_at)
     VALUES(?,?,?,?,?)`).run(run,f.owner,fp,JSON.stringify(plan),110);
  f.sql.prepare('INSERT INTO owner_kaggle_stage_stops VALUES(?,?,?,?,?)').run(run,f.owner,fp,plan.commit,111);
  for(const op of ['kaggle_dataset_create','kaggle_kernel_push']){
    const kernel=op==='kaggle_kernel_push',hash=(kernel?'b':'d').repeat(64);
    f.sql.prepare('INSERT INTO owner_provider_operation_claims VALUES(?,?,?,?,?,?,?,?,?)').run(
      run,f.owner,fp,op,kernel?'sending':'completed',kernel?null:1,'owner/gc-source-'+run,kernel?1:null,hash);
    f.sql.prepare('INSERT INTO owner_kaggle_sandboxes VALUES(?,?,?,?,?,?,?,?,?,?)').run(
      run,f.owner,fp,op,hash,kernel?sandbox:'sb-Upload123456',kernel?114:112,null,kernel?'validate':null,null);
  }
  const record={run,fingerprint:fp,sandbox,image,observed_at:120,exit_code:80};
  f.env.OWNER_KAGGLE_VALIDATION_STOP=JSON.stringify(record);
  return record;
}

test('both Kaggle holds survive expired or removed selections without status, result or cancellation side effects',async()=>{
  const f=await independentFixture();
  try {
    const stop=validationStopFixture(f);
    addExperimentHistoryTables(f);
    f.sql.prepare('UPDATE training_plans SET registration_id=?,expires_at=102 WHERE id=?')
      .run(f.input.registration_id,stop.run);
    const call=(name,args,owner=f.owner)=>dispatchMcpTool(name,args,new Request('https://site.invalid/mcp'),
      f.env,{}, {owner_id:owner},{trainingAdapterConfigured:()=>true,
        trainingDelegate:async()=>{f.calls.push(name);throw new Error('unexpected adapter');}});
    const writes=()=>f.sql.prepare('SELECT total_changes() AS n').get().n;
    const before=writes();
    const held=[f.runId,stop.run];
    for(const config of ['active','expired','removed']){
      if(config==='expired') f.env.OWNER_KAGGLE_INDEPENDENT_EVALUATION=JSON.stringify({...f.selection,until:120});
      if(config==='removed'){
        delete f.env.OWNER_ISOLATED_KAGGLE_FINGERPRINT;
        delete f.env.OWNER_KAGGLE_VALIDATION_STOP;
      }
      const list=await f.request('training_list');
      assert.deepEqual(list.machine_state.kaggle_recoveries.map(x=>x.run_id),held);
      assert.equal(list.machine_state.kaggle_recovery.run_id,f.runId);
      assert.deepEqual(list.machine_state.kaggle_recoveries[1].sender_diagnostic,{sender_stage:'validate'});
      assert.ok(!list.next_allowed_actions.includes('training_status'));
      assert.equal((await call('training_list',{},'other')).machine_state.kaggle_recoveries,undefined);
      const args={provider:'kaggle',state:'uncertain',limit:1};
      const first=await call('experiment_list',args);
      assert.ok(first.page.has_more);
      const second=await call('experiment_list',{...args,cursor:first.page.next_cursor});
      assert.deepEqual([...first.experiments,...second.experiments].map(x=>x.run_id),held);
      assert.equal((await call('experiment_list',{...args,state:'dispatching'})).experiments.length,0);
      for(const row of [...list.machine_state.runs,...first.experiments,...second.experiments]){
        assert.equal(row.state,'uncertain');
        assert.equal(row.resubmit_allowed,false);
        assert.equal(row.cleanup_state,'unknown');
        assert.deepEqual(row.next_allowed_actions,[]);
      }
      for(const run_id of held){
        for(const [name,flags={}] of [['training_status'],['training_status',{saved_only:true}],
          ['training_status',{reconcile_kaggle_cleanup:true}],['experiment_status'],['experiment_result'],
          ['training_cancel'],['experiment_cancel']]){
          const reply=await call(name,{run_id,...flags});
          assert.equal(reply.blocking_reason,name.endsWith('cancel')?'PROVIDER_CANCEL_UNSUPPORTED':'KAGGLE_PREVIOUS_SEND_UNCONFIRMED');
          assert.deepEqual(reply.machine_state.kaggle_recovery,list.machine_state.kaggle_recoveries.find(x=>x.run_id===run_id));
          assert.doesNotMatch(JSON.stringify(reply),/sb-|binding_sha256|plan_fingerprint|gc-source-|approved_plan/);
        }
      }
      assert.deepEqual(f.calls,[]);
      assert.equal(writes(),before);
    }
  } finally {f.close();}
});

test('a saved Kaggle result or a version receipt takes precedence over an old validation hold',async()=>{
  const f=await independentFixture();
  try {
    const stop=validationStopFixture(f);
    addExperimentHistoryTables(f);
    f.sql.prepare('UPDATE training_plans SET registration_id=?,provider_result_json=? WHERE id=?')
      .run(f.input.registration_id,JSON.stringify({state:'failed',exit_code:1}),stop.run);
    const list=(await f.request('training_list')).machine_state;
    assert.equal(list.kaggle_recovery.run_id,f.runId);
    assert.equal(list.kaggle_recoveries,undefined);
    const saved=await handleTrainingTool('training_status',{run_id:stop.run,saved_only:true},{env:f.env,owner:f.owner});
    const {experiments}=await dispatchMcpTool('experiment_list',{provider:'kaggle',state:'failed'},
      new Request('https://site.invalid/mcp'),f.env,{}, {owner_id:f.owner},{});
    for(const row of [saved.machine_state,list.runs.find(x=>x.run_id===stop.run),experiments[0]]){
      assert.equal(row.state,'failed');
      assert.equal(row.result_available,true);
      assert.equal(row.cleanup_state,'unknown');
    }
    f.sql.prepare('UPDATE training_plans SET provider_result_json=NULL WHERE id=?').run(stop.run);
    f.sql.prepare("UPDATE owner_provider_operation_claims SET state='completed',provider_version=1 WHERE plan_id=? AND operation='kaggle_kernel_push'").run(stop.run);
    assert.equal((await f.request('training_list')).machine_state.kaggle_recoveries,undefined);
    assert.deepEqual(f.calls,[]);
  } finally {f.close();}
});

test('a reviewed stopped validation failure permits one unrelated Kaggle experiment and no replay',async()=>{
  const f=await independentFixture();
  try {
    const record=validationStopFixture(f);
    const pending=await pendingKaggleSend(f.env,f.owner);
    const hint=()=>independentKaggleHint(f.env,f.owner,pending);
    for (const patch of [{exit_code:0},{sandbox:'sb-OtherSandbox'},{fingerprint:f.fingerprint},
      {observed_at:111},{image:'im-OtherImage'},{run:f.runId},{unknown:true}]){
      f.env.OWNER_KAGGLE_VALIDATION_STOP=JSON.stringify({...record,...patch});
      assert.equal(await hint(),null);
    }
    f.env.OWNER_KAGGLE_VALIDATION_STOP=JSON.stringify(record);
    assert.equal((await hint()).entrypoint,f.selection.entrypoint);
    for (const patch of [{entrypoint:'examples/other.py'},{commit:'7'.repeat(40)}]) {
      f.env.OWNER_KAGGLE_INDEPENDENT_EVALUATION=JSON.stringify({...f.selection,...patch});
      assert.equal(await hint(),null);
    }
    f.env.OWNER_KAGGLE_INDEPENDENT_EVALUATION=JSON.stringify(f.selection);
    const a=await f.prepare('different-validated-evaluation-1');
    const b=await f.prepare('different-validated-evaluation-2');
    assert.ok(a.next_allowed_actions.includes('training_submit'),a.blocking_reason);
    const {run_id:run,plan_fingerprint:fp}=a.machine_state;
    const now=Math.floor(Date.now()/1000);
    const gate=await kagglePlanGate(f.env,f.owner,run,fp,a.approved_plan,now);
    assert.equal(gate.blocker,null);
    assert.ok(await authorizeTrainingMcpSubmit(f.db,f.owner,run,fp,f.plan.control_plane_sha,now));
    const auth=await getTrainingAuthorization(f.db,f.owner,run,fp);
    const claim=()=>claimTrainingDispatch(f.db,f.owner,run,fp,now,30000000,auth,30000000,
      {...gate.isolation,kind:'owner_kaggle_stage',source:'owner_selected_training',requestedMicrousd:100000});
    f.sql.exec('CREATE TEMP TABLE before_changes AS SELECT * FROM owner_kaggle_sandboxes');
    for(const change of ["sender_stage='sending'","sender_stage=NULL","sender_http_status=403",
      'stopped_at=NULL',"sandbox_id='sb-AnotherSandbox'","binding_sha256='x'","owner_id='another'"]){
      f.sql.prepare("UPDATE owner_kaggle_sandboxes SET "+change+" WHERE operation='kaggle_kernel_push' AND plan_id=?").run(record.run);
      assert.equal(await hint(),null);
      assert.equal(await claim(),null);
      f.sql.exec('DELETE FROM owner_kaggle_sandboxes; INSERT INTO owner_kaggle_sandboxes SELECT * FROM before_changes');
    }
    assert.ok(await claim());
    assert.equal(await claim(),null);
    f.sql.prepare('UPDATE training_plans SET cleanup_confirmed_at=? WHERE id=?').run(now+1,run);
    assert.equal(await hint(),null);
    assert.equal((await trainingPlanState(f.env,f.owner,b.machine_state.run_id,false,()=>true)).blocking_reason,
      'KAGGLE_PREVIOUS_SEND_UNCONFIRMED');
    for(const id of [record.run,f.runId]) {
      assert.equal(f.sql.prepare("SELECT state FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_kernel_push'").get(id).state,'sending');
      assert.equal(f.sql.prepare("SELECT cleanup_confirmed_at FROM training_plans WHERE id=?").get(id).cleanup_confirmed_at,null);
    }
  }finally{f.close();}
});

test('a validation stop preserves both unresolved holds and permits unrelated provider preflight', async()=>{
  const f=await independentFixture();
  try {
    const record=validationStopFixture(f);
    const now=Math.floor(Date.now()/1000),run='9'.repeat(32);
    for(const [provider,kind] of [['runpod_gpu','owner_runpod_stage'],['huggingface_space','owner_hf_evaluation'],['modal',undefined]]) {
      const plan={...f.plan,provider,commit:'8'.repeat(40),manifest:{task:'evaluate',entrypoint:'test.py'}};
      f.sql.prepare('INSERT OR REPLACE INTO training_plans(id,owner_id,plan_json) VALUES(?,?,?)').run(run,f.owner,JSON.stringify(plan));
      const rules={kind,source:'owner_selected_training',isolatedKaggleFingerprint:f.fingerprint};
      const check=()=>findTrainingLeaseHolder(f.db,f.owner,run,now,rules);
      assert.equal((await check()).id,record.run);
      rules.kaggleMountStop=f.env.OWNER_KAGGLE_VALIDATION_STOP;
      assert.equal(await check(),null);
      f.sql.prepare('UPDATE training_plans SET plan_json=? WHERE id=?')
        .run(JSON.stringify({...plan,checkpoint_source:{run_id:record.run}}),run);
      assert.ok(await check());
    }
  }finally{f.close();}
});

// A completed notebook can coexist with two older protected attempts. Its
// resumable output is distinct from evidence that the provider freed resources.
function addCompletedEvaluation(f) {
  const run='8'.repeat(32),fp='8'.repeat(64);
  const plan={...f.plan,repository:f.selection.repository,commit:f.selection.commit,
    manifest:evaluationManifest('kaggle',f.selection.entrypoint)};
  f.sql.prepare('INSERT INTO training_plans(id,owner_id,fingerprint,plan_json,dispatch_claimed_at) VALUES(?,?,?,?,?)')
    .run(run,f.owner,fp,JSON.stringify(plan),200);
  f.sql.prepare('INSERT INTO owner_kaggle_stage_stops VALUES(?,?,?,?,?)').run(run,f.owner,fp,plan.commit,201);
  for(const operation of ['kaggle_dataset_create','kaggle_kernel_push']) {
    const kernel=operation==='kaggle_kernel_push',binding=(kernel?'9':'4').repeat(64);
    f.sql.prepare('INSERT INTO owner_provider_operation_claims VALUES(?,?,?,?,?,?,?,?,?)').run(
      run,f.owner,fp,operation,'completed',1,'owner/gc-source-'+run,kernel?1:null,binding);
    f.sql.prepare('INSERT INTO owner_kaggle_sandboxes VALUES(?,?,?,?,?,?,?,?,?,?)').run(
      run,f.owner,fp,operation,binding,kernel?'sb-Notebook1234':'sb-Dataset1234',kernel?205:202,null,null,null);
    if (kernel) f.sql.prepare('INSERT INTO owner_kaggle_kernel_observations VALUES(?,?,?,?,?,?,?)')
      .run(run,f.owner,fp,binding,1,'complete',240);
  }
  return run;
}

test('one separate prepaid RunPod stage leaves both protected sends and the saved Kaggle result intact',async()=>{
  const f=await independentFixture();
  try {
    validationStopFixture(f);
    const done=addCompletedEvaluation(f);
    delete f.env.OWNER_KAGGLE_INDEPENDENT_EVALUATION;
    const now=Math.floor(Date.now()/1000),run='9'.repeat(32);
    const env={...f.env,OWNER_RUNPOD_RELEASE_ENABLED:'true',OWNER_RUNPOD_ENDPOINT_ID:'owner-test',
      OWNER_RUNPOD_WORKER_IMAGE:'ghcr.io/unjuno/gpu-control-runpod-owner@sha256:'+'a'.repeat(64),
      OWNER_RUNPOD_STAGE_IMAGE_ID:'im-StageImage12345',OWNER_RUNPOD_GPU_PROFILE:'RTX A5000',
      OWNER_RUNPOD_MAX_HOURLY_MICROUSD:'750000',OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT:String(now+6000),
      OWNER_TRAINING_QUOTE_EXPIRES_AT:String(now+6000),OWNER_TRAINING_STAGING_HOURLY_MICROUSD:'166000'};
    const manifest=evaluationManifest('runpod_gpu','examples/other.py','RTX A5000');
    const manifest_json=JSON.stringify(manifest);
    const preview={blocking_reason:'OWNER_RUNPOD_ADAPTER_NOT_READY',machine_state:{provider:'runpod_gpu',
      registration_id:f.input.registration_id,execution_spec_id:'5'.repeat(32),repository:f.selection.repository,
      commit:f.selection.commit,manifest,manifest_sha256:await sha256Hex(manifest_json),source_readiness:{ready:true},
      experiment_overlay:{manifest_json,lock_text:NO_WHEELS},
      dependency_lock:{path:manifest.dependencies_lock,sha256:await sha256Hex(NO_WHEELS)},
      requested_runtime_seconds:120,requested_max_cost_microusd:1000000}};
    env.OWNER_RUNPOD_COST_EVIDENCE=prepaidFixture(buildOwnerRunpodDraft(env,preview,now),now);
    const plan=buildOwnerRunpodDraft(env,preview,now,15000000);
    assert.equal(plan.release_bound,true);
    assert.equal(plan.estimated_total_compute_microusd,205765);
    const json=JSON.stringify(plan),fp=await sha256Hex(JSON.stringify([f.owner,json]));
    f.sql.prepare('INSERT INTO training_plans(id,owner_id,fingerprint,plan_json,expires_at) VALUES(?,?,?,?,?)')
      .run(run,f.owner,fp,json,now+600);
    assert.ok(await authorizeTrainingMcpSubmit(f.db,f.owner,run,fp,plan.control_plane_sha,now));
    const auth=await getTrainingAuthorization(f.db,f.owner,run,fp);
    const claim=patch=>claimTrainingDispatch(f.db,f.owner,run,fp,now,30000000,auth,30000000,{
      isolatedKaggleFingerprint:f.fingerprint,kaggleMountStop:env.OWNER_KAGGLE_VALIDATION_STOP,
      kaggleStoppedFenceReady:true,kind:'owner_runpod_stage',source:'owner_selected_training',
      requestedMicrousd:plan.estimated_staging_cost_microusd,...patch});
    assert.equal(await claim(),null,'an old terminal observation alone is insufficient');
    f.sql.prepare('UPDATE training_plans SET provider_result_json=? WHERE id=?').run(JSON.stringify({
      state:'completed_gpu_unverified',execution_kind:'owner_selected_python',exit_code:0,
      metrics:{sha256:'a'.repeat(64),values:{count:1}}}),done);
    const rows=()=>f.sql.prepare(`SELECT p.*,k.state FROM training_plans p
      JOIN owner_provider_operation_claims k ON k.plan_id=p.id
      WHERE k.operation='kaggle_kernel_push' ORDER BY p.id`).all();
    const before=rows();
    assert.equal(before.length,3);
    for(const patch of [{isolatedKaggleFingerprint:null},{kaggleMountStop:null},{kaggleStoppedFenceReady:false}])
      assert.equal(await claim(patch),null);
    const reservations=()=>f.sql.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations').all();
    assert.equal(reservations().length,0);
    assert.ok(await claim());
    assert.equal(await claim(),null);
    assert.deepEqual(reservations().map(r=>r.reserved_microusd),[92223]);
    assert.deepEqual(rows(),before);
  }finally{f.close();}
});

// No provider is contacted. The approved, independent evaluation must have
// complete receipts before another explicitly different request is eligible.
async function continuationFixture() {
  const f=await independentFixture();
  const stop=validationStopFixture(f),done=addCompletedEvaluation(f);
  const receipt={state:'completed_gpu_unverified',execution_kind:'owner_selected_python',exit_code:0,
    metrics:{sha256:'a'.repeat(64),values:{score:1}}};
  const now=Math.floor(Date.now()/1000);
  const reviewed={previous:f.runId,completed:done,issued_at:now,until:now+3600};
  delete f.env.OWNER_KAGGLE_INDEPENDENT_EVALUATION;
  f.env.OWNER_KAGGLE_STOPPED_FENCE_ENABLED='true';
  const enable=(patch={})=>{f.env.OWNER_KAGGLE_EVALUATION_WINDOW=JSON.stringify({...reviewed,...patch});};
  const saved=JSON.stringify(receipt);
  f.sql.prepare("UPDATE training_plans SET provider_result_json=?,plan_json=json_set(plan_json,'$.runtime_seconds',120) WHERE id=?").run(saved,done);
  const pending=await pendingKaggleSend(f.env,f.owner);
  const hint=()=>independentKaggleHint(f.env,f.owner,pending,now);
  const prepare=(entrypoint,key)=>prepareTrainingPlan(f.env,f.owner,
    {...f.input,experiment_manifest:evaluationManifest('kaggle',entrypoint),idempotency_key:key},
    async()=>null,()=>true);
  globalThis.fetch=async (_url,options)=>{
    assert.equal(options?.method,'HEAD');
    return new Response(null,{status:200});
  };
  return {...f,now,enable,done,stop,reviewed,hint,prepare,receipt};
}

test('verified Kaggle continuation stays closed by default and requires a current operator window and every completed receipt',async()=>{
  const f=await continuationFixture();
  try {
    assert.equal(await f.hint(),null);
    for (const change of [{previous:f.done},{until:f.now},{until:f.now+86401},
      {issued_at:f.now+1},{issued_at:f.now-86400},{issued_at:undefined},{issued_at:String(f.now)},
      {completed:f.runId},{completed:f.stop.run},{extra:true},{until:String(f.now+20)}]) {
      f.enable(change);
      assert.equal(await f.hint(),null);
    }
    f.enable();
    const hint=await f.hint();
    assert.equal(hint?.mode,'verified_continuation');
    assert.equal(hint.max_cost_microusd,0);
    assert.equal(hint.runtime_seconds,120);
    assert.equal(hint.can_resubmit_previous,false);
    assert.equal(JSON.stringify(hint).includes(f.done),false);
    assert.equal((await f.prepare(f.selection.entrypoint,'reject-finished-same-experiment')).blocking_reason,
      'KAGGLE_PREVIOUS_SEND_UNCONFIRMED');
    const before=()=>f.sql.prepare('SELECT id,provider_result_json,cleanup_confirmed_at FROM training_plans WHERE dispatch_claimed_at IS NOT NULL ORDER BY id').all();
    const records=before();
    for (const [table,change,column='plan_id'] of [
      ['training_plans','provider_result_json=NULL','id'],
      ['training_plans',"provider_result_json='{}'",'id'],
      ['training_plans',"provider_result_json=json_set(provider_result_json,'$.metrics.sha256','invalid')",'id'],
      ['training_plans',"plan_json=json_set(plan_json,'$.gpu_count',2)",'id'],
      ['training_plans',"plan_json=json_set(plan_json,'$.accelerator','Other')",'id'],
      ['training_plans',"plan_json=json_set(plan_json,'$.kaggle_runtime_package_names',json('[\"torch\"]'))",'id'],
      ['training_plans','cancel_requested_at=211','id'],
      ['owner_kaggle_sandboxes','stopped_at=NULL'],
      ['owner_kaggle_stage_stops',"source_commit='foreign'"],
      ['owner_kaggle_kernel_observations',"provider_state='queued'"],
      ['owner_kaggle_kernel_observations','observed_at=201'],
      ['owner_kaggle_kernel_observations',"owner_id='other'"],
      ['owner_provider_operation_claims','provider_version=2'],
    ]) {
      f.sql.exec('SAVEPOINT missing_evidence');
      f.sql.prepare(`UPDATE ${table} SET ${change} WHERE ${column}=?`).run(f.done);
      assert.equal(await f.hint(),null,change);
      f.sql.exec('ROLLBACK TO missing_evidence; RELEASE missing_evidence');
    }
    assert.deepEqual(before(),records);
  }finally{f.close();}
});

test('a different chat may recover only during the reviewed Kaggle window and cannot reauthorize a held plan',async()=>{
  const f=await continuationFixture();
  try {
    f.enable({until:f.now+86400});
    assert.equal((await f.hint())?.mode,'verified_continuation');
    const p=await f.prepare('examples/second_file.py','continuation-different-chat');
    const id=p.machine_state.run_id;
    const read=()=>resumePlan(f,id);
    assert.deepEqual((await read()).approved_plan,p.approved_plan);
    f.enable({issued_at:f.now-30,until:f.now-1});
    const denied=await read();
    assert.equal(denied.status,'blocked');
    assert.equal(denied.approved_plan,undefined);
    assert.equal(denied.next_allowed_actions.includes('training_submit'),false);
    assert.equal(f.sql.prepare('SELECT COUNT(*) AS n FROM training_authorizations').get().n,0);
    assert.equal(f.sql.prepare('SELECT COUNT(*) AS n FROM modal_compute_budget_reservations').get().n,0);
  } finally {f.close();}
});

test('reviewed Kaggle continuation rechecks evidence in the atomic claim and serializes two new requests',async()=>{
  const f=await continuationFixture();
  try {
    f.enable({until:f.now+45});
    const a=await f.prepare('examples/new_eval.py','new-explicit-standalone-evaluation-1');
    const b=await f.prepare('examples/other_eval.py','new-explicit-standalone-evaluation-2');
    const makeClaim=async p=>{
      assert.ok(p.next_allowed_actions.includes('training_submit'),p.blocking_reason||p.human_summary);
      const {run_id:run,plan_fingerprint:fp}=p.machine_state;
      const gate=await kagglePlanGate(f.env,f.owner,run,fp,p.approved_plan,f.now);
      assert.equal(gate.blocker,null);
      assert.ok(await authorizeTrainingMcpSubmit(f.db,f.owner,run,fp,f.plan.control_plane_sha,f.now));
      const auth=await getTrainingAuthorization(f.db,f.owner,run,fp);
      return (time=f.now,stopped=true)=>claimTrainingDispatch(f.db,f.owner,run,fp,time,30000000,auth,30000000,
        {...gate.isolation,kind:'owner_kaggle_stage',source:'owner_selected_training',kaggleStoppedFenceReady:stopped,
         requestedMicrousd:p.approved_plan.staging_max_cost_microusd});
    };
    const claimA=await makeClaim(a),claimB=await makeClaim(b);
    const prior=()=>f.sql.prepare('SELECT * FROM training_plans WHERE id IN (?,?,?) ORDER BY id').all(f.runId,f.stop.run,f.done);
    const before=prior();
    assert.equal(await claimA(f.now,false),null);
    assert.equal(await claimA(f.now+45),null);
    f.sql.prepare('CREATE TEMP TABLE previous_plan AS SELECT * FROM training_plans WHERE id=?').run(f.runId);
    f.sql.prepare('DELETE FROM training_plans WHERE id=?').run(f.runId);
    assert.equal(await claimA(),null);
    f.sql.exec('INSERT INTO training_plans SELECT * FROM previous_plan; DROP TABLE previous_plan');
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,0);
    f.sql.prepare("UPDATE owner_kaggle_kernel_observations SET provider_state='pending' WHERE plan_id=?").run(f.done);
    assert.equal(await claimA(),null);
    f.sql.prepare("UPDATE owner_kaggle_kernel_observations SET provider_state='complete' WHERE plan_id=?").run(f.done);
    const claims=await Promise.all([claimA(),claimB()]);
    assert.equal(claims.filter(Boolean).length,1);
    assert.equal(await f.hint(),null);
    assert.equal(await claimA(),null);
    assert.equal(await claimB(),null);
    assert.equal(f.sql.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,1);
    assert.deepEqual(prior(),before);
  }finally{f.close();}
});

test('verified Kaggle continuation never offers next work while original evidence, configuration or receipt is inconsistent',async()=>{
  const f=await continuationFixture();
  try {
    f.enable();
    assert.ok(await f.hint());
    f.env.OWNER_KAGGLE_INDEPENDENT_EVALUATION=JSON.stringify(f.selection);
    assert.equal(await f.hint(),null);
    delete f.env.OWNER_KAGGLE_INDEPENDENT_EVALUATION;
    f.env.OWNER_KAGGLE_STOPPED_FENCE_ENABLED='false';
    assert.equal(await f.hint(),null);
    f.env.OWNER_KAGGLE_STOPPED_FENCE_ENABLED='true';
    assert.equal(await independentKaggleHint(f.env,'other',await pendingKaggleSend(f.env,f.owner),f.now),null);
    for(const [stmt,target] of [
      ["UPDATE owner_kaggle_sandboxes SET stopped_at=NULL WHERE plan_id=?",f.runId],
      ["UPDATE owner_kaggle_stage_stops SET source_commit='wrong' WHERE plan_id=?",f.runId],
      ["UPDATE owner_provider_operation_claims SET dataset_version=2 WHERE plan_id=?",f.runId],
      ["UPDATE owner_kaggle_sandboxes SET sender_http_status=201 WHERE plan_id=?",f.stop.run],
      ["UPDATE training_plans SET provider_result_json='{' WHERE id=?",f.done],
      ["UPDATE training_plans SET provider_result_json=json_set(provider_result_json,'$.exit_code',json('false')) WHERE id=?",f.done],
      ["UPDATE training_plans SET plan_json=json_set(plan_json,'$.runtime_seconds',300) WHERE id=?",f.done],
      ["UPDATE training_plans SET plan_json=json_set(plan_json,'$.paid_fallback_allowed',json('true')) WHERE id=?",f.done],
      ["UPDATE owner_kaggle_kernel_observations SET provider_version=2 WHERE plan_id=?",f.done],
      ["UPDATE owner_kaggle_sandboxes SET binding_sha256='unrelated' WHERE plan_id=?",f.done],
      ["UPDATE training_plans SET provider_result_json=json_set(provider_result_json,'$.metrics.values',json('[]')) WHERE id=?",f.done],
    ]){
      f.sql.exec('SAVEPOINT changed');
      f.sql.prepare(stmt).run(target);
      assert.equal(await f.hint(),null,stmt);
      f.sql.exec('ROLLBACK TO changed; RELEASE changed');
    }
    assert.ok(await f.hint());
    assert.deepEqual(f.calls,[]);
  }finally{f.close();}
});

test('reviewed Kaggle continuation preserves confirmation and reservations across a lost response and the next completed evaluation',async()=>{
  const f=await continuationFixture();
  try {
    f.enable();
    const file='examples/one_new_file.py';
    const a=await f.prepare(file,'explicit-standalone-no-replay-on-response-loss');
    const {run_id:run,plan_fingerprint:fp}=a.machine_state;
    const payload={run_id:run,plan_fingerprint:fp,approved_plan:a.approved_plan};
    const sent=[];
    const delegate=async(_env,_owner,tool,body)=>{
      if(tool==='experiment_capabilities')return {machine_state:{owner_kaggle_stage:f.readiness}};
      assert.equal(tool,'training_submit');
      assert.equal(body.plan.manifest.entrypoint,file);
      sent.push(body.plan.commit);
      return {state:'staging'};
    };
    const submit=()=>submitTrainingPlan(f.env,f.owner,payload,delegate,()=>true,async()=>null);
    const first=await submit();
    assert.equal(first.machine_state.state,'staging',first.blocking_reason||first.human_summary);
    assert.equal(await f.hint(),null);
    await submit();
    assert.deepEqual(sent,[f.selection.commit]);
    assert.ok(f.sql.prepare('SELECT consumed_at FROM training_authorizations WHERE plan_id=?').get(run).consumed_at);
    const at=f.sql.prepare('SELECT dispatch_claimed_at AS at FROM training_plans WHERE id=?').get(run).at;
    f.sql.prepare('INSERT INTO owner_kaggle_stage_stops VALUES(?,?,?,?,?)').run(run,f.owner,fp,f.selection.commit,at);
    for (const operation of ['kaggle_dataset_create','kaggle_kernel_push']){
      const kernel=operation==='kaggle_kernel_push',binding=(kernel?'b':'c').repeat(64);
      f.sql.prepare('INSERT INTO owner_provider_operation_claims VALUES(?,?,?,?,?,?,?,?,?)').run(
        run,f.owner,fp,operation,'completed',1,'owner/gc-source-'+run,kernel?1:null,binding);
      f.sql.prepare('INSERT INTO owner_kaggle_sandboxes VALUES(?,?,?,?,?,?,?,?,?,?)').run(
        run,f.owner,fp,operation,binding,kernel?'sb-SecondEval123':'sb-SecondUpload123',at,null,null,null);
      if(kernel)f.sql.prepare('INSERT INTO owner_kaggle_kernel_observations VALUES(?,?,?,?,?,?,?)')
        .run(run,f.owner,fp,binding,1,'complete',at);
    }
    assert.equal(await f.hint(),null,'terminal status alone cannot authorize a new evaluation');
    f.sql.prepare('UPDATE training_plans SET provider_result_json=? WHERE id=?').run(JSON.stringify(f.receipt),run);
    const status=await independentKaggleHint(f.env,f.owner,await pendingKaggleSend(f.env,f.owner),at);
    assert.equal(status.mode,'verified_continuation');
    assert.equal((await f.prepare(file,'same-source-new-key')).blocking_reason,'KAGGLE_PREVIOUS_SEND_UNCONFIRMED');
    assert.equal((await f.prepare('examples/other.py','protected-mount-source')).blocking_reason,'KAGGLE_PREVIOUS_SEND_UNCONFIRMED');
    const b=await f.prepare('examples/another_projection.py','different-next-explicit-owner-intent');
    assert.ok(b.next_allowed_actions.includes('training_submit'));
    assert.equal(f.sql.prepare('SELECT count(*) AS n FROM modal_compute_budget_reservations').get().n,1);
    assert.equal(f.sql.prepare('SELECT count(*) AS n FROM owner_provider_operation_claims WHERE state=?').get('sending').n,2);
    assert.equal(f.sql.prepare('SELECT count(*) AS n FROM training_plans WHERE cleanup_confirmed_at IS NOT NULL').get().n,0);
    assert.deepEqual(sent,[f.selection.commit]);
  }finally{f.close();}
});
