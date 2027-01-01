import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { spawnSync } from "node:child_process";
import test from "node:test";
import { claimTrainingDispatch, findTrainingLeaseHolder, cpuStageLeaseEvidence } from "./training_dispatch_claim.js";

function fixture({failAt=-1}={}) {
  const raw=new DatabaseSync(":memory:");
  raw.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,expires_at INTEGER,
    cancelled_at INTEGER,dispatch_claimed_at INTEGER,dispatch_rejection TEXT,cleanup_confirmed_at INTEGER,
    cancel_requested_at INTEGER,provider_result_json TEXT);
    CREATE TABLE training_authorizations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,authorization_id TEXT,
    authorization_reference TEXT,control_plane_sha TEXT,authorization_source TEXT,authorized_by TEXT,
    decision_record_id TEXT,authorized_at INTEGER,consumed_at INTEGER,expires_at INTEGER);
    CREATE TABLE training_cancelled_stage_admissions(owner_id TEXT,run_id TEXT,fingerprint TEXT,observed_at INTEGER,
    recorded_at INTEGER,attestation_json TEXT,PRIMARY KEY(owner_id,run_id,fingerprint));
    CREATE TABLE modal_compute_budget_policy(scope TEXT,per_run_limit_microusd INTEGER,monthly_limit_microusd INTEGER);
    INSERT INTO modal_compute_budget_policy VALUES('workspace',1000000,30000000);
    CREATE TABLE modal_gpu_admission_policy(scope TEXT,admission_enabled INTEGER);
    INSERT INTO modal_gpu_admission_policy VALUES('workspace',1);
    CREATE TABLE provider_free_policies(provider TEXT,max_cost_microusd INTEGER,paid_fallback_allowed INTEGER);
    INSERT INTO provider_free_policies VALUES('kaggle',0,0);
    CREATE TABLE provider_budget_policies(provider TEXT,monthly_limit_microusd INTEGER,per_run_limit_microusd INTEGER);
    INSERT INTO provider_budget_policies VALUES('runpod_gpu',NULL,1000000);
    CREATE TABLE provider_budget_reservations(run_id TEXT,provider TEXT,period_key TEXT,reserved_microusd INTEGER);
    CREATE TABLE modal_compute_budget_reservations(run_id TEXT PRIMARY KEY,source TEXT,plan_fingerprint TEXT,
      period_key TEXT,reserved_microusd INTEGER,created_at INTEGER);
    CREATE TABLE owner_kaggle_dataset_verifications(plan_id TEXT,owner_id TEXT,fingerprint TEXT,binding_sha256 TEXT,
      dataset_id TEXT,dataset_version INTEGER,state TEXT,sandbox_id TEXT,sandbox_stopped_at INTEGER,verified_at INTEGER,not_created_at INTEGER);`);
  const db={prepare(sql){return {bind(...values){return {sql,values};}};},async batch(statements){
    raw.exec("BEGIN"); try {const results=statements.map(({sql,values},index)=>{
      if(index===failAt)throw Error("injected batch failure");
      const st=raw.prepare(sql); if(sql.includes("RETURNING")){const rows=st.all(...values);return {results:rows,meta:{changes:rows.length}};}
      const r=st.run(...values);return {results:[],meta:{changes:Number(r.changes)}};
    });raw.exec("COMMIT");return results;}catch(e){raw.exec("ROLLBACK");throw e;}
  }};
  return {raw,db};
}
const now=1796909000, owner="owner", old="a99f535884854069b39b332e32290c0b", oldFp="4bdf46d267e062c8020da4dccb048de9b0c30fc98a1d864ea9f4a63beeca10a4";
const funded={provider_charge_hard_capped:true,release_bound:true,funding:{evidence_sha256:'9'.repeat(64),
  expires_at:now+600,automatic_retries:0,staging_microusd:10000,maximum_total_microusd:95000}};
function setup(raw,{proof=true,otherPending=false}={}) {
  const insert=raw.prepare("INSERT INTO training_plans VALUES (?,?,?,?,?,?,?,?,?,?,?)");
  const plan=JSON.stringify({execution_kind:"owner_selected_python",max_cost_microusd:500000});
  insert.run(old,owner,oldFp,plan,now-100,null,now-300,null,null,now-10,null);
  if(otherPending)insert.run("e".repeat(32),owner,"e".repeat(64),plan,now-100,null,now-200,null,null,null,null);
  for(const ch of ["b","c"])insert.run(ch.repeat(32),owner,ch.repeat(64),plan,now+600,null,null,null,null,null,null);
  raw.prepare("INSERT INTO modal_compute_budget_reservations VALUES(?,?,?,?,?,?)").run(old,"owner_selected_training",oldFp,"2026-12",500000,now-300);
  if(proof)raw.prepare("INSERT INTO training_cancelled_stage_admissions VALUES(?,?,?,?,?,?)").run(owner,old,oldFp,now,now,"{}");
  const authorizations={};
  for(const ch of ["b","c"]){const id=ch.repeat(32),fp=ch.repeat(64),auth={authorization_id:"d".repeat(32),authorization_reference:"e".repeat(64),control_plane_sha:"f".repeat(40),authorization_source:"chatgpt_mcp_write_confirmation",authorized_by:owner,decision_record_id:`training-plan:${id}:${fp}`};authorizations[id]=auth;
    raw.prepare("INSERT INTO training_authorizations VALUES(?,?,?,?,?,?,?,?,?,?,?,?)").run(id,owner,fp,auth.authorization_id,auth.authorization_reference,auth.control_plane_sha,auth.authorization_source,owner,auth.decision_record_id,now-2,null,now+600);
  }return authorizations;
}
const attempt=(db,id,auth,legacyFenceReady=true)=>claimTrainingDispatch(db,owner,id,id[0].repeat(64),now,30000000,auth,30000000,{source:"owner_selected_training",requestedMicrousd:500000,legacyFenceReady});

test("cancelled CPU-stage evidence permits one active new plan while preserving old cleanup and budget", async()=>{
  const {raw,db}=fixture(), auth=setup(raw), one="b".repeat(32),two="c".repeat(32);
  const [first,second]=await Promise.all([attempt(db,one,auth[one]),attempt(db,two,auth[two])]);
  assert.ok(first); assert.equal(second,null);
  assert.equal(raw.prepare("SELECT cleanup_confirmed_at FROM training_plans WHERE id=?").get(old).cleanup_confirmed_at,null);
  assert.equal(raw.prepare("SELECT count(*) n FROM training_cancelled_stage_admissions").get().n,1);
  assert.equal(raw.prepare("SELECT count(*) n FROM modal_compute_budget_reservations").get().n,2);
  assert.equal(await claimTrainingDispatch(db,owner,one,one[0].repeat(64),now+1,30000000,
    auth[one],30000000,{source:"owner_selected_training",requestedMicrousd:500000,legacyFenceReady:true}),null);
  assert.equal(raw.prepare("SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?").get(one).reserved_microusd,
    500000,"retrying an existing Modal run must preserve its reservation");
  raw.prepare("UPDATE training_plans SET cleanup_confirmed_at=? WHERE id=?").run(now+1,one);
  assert.ok(await attempt(db,two,auth[two]));
  assert.equal(raw.prepare("SELECT count(*) n FROM modal_compute_budget_reservations").get().n,3);
  assert.equal(raw.prepare("SELECT cleanup_confirmed_at FROM training_plans WHERE id=?").get(old).cleanup_confirmed_at,null);
  raw.close();
});

test('RunPod CPU stage reserves only its own Modal cost and enforces its provider policy', async()=>{
  const {raw,db}=fixture(), auth=setup(raw,{proof:false}), run='b'.repeat(32);
  raw.prepare('DELETE FROM training_plans WHERE id=?').run(old);
  raw.prepare('DELETE FROM modal_compute_budget_reservations WHERE run_id=?').run(old);
  raw.prepare('UPDATE modal_gpu_admission_policy SET admission_enabled=0').run();
  const plan={...funded,execution_kind:'owner_selected_python',provider:'runpod_gpu',paid:true,paid_fallback_allowed:false,
    max_cost_microusd:100000,staging_hourly_microusd:18000,staging_max_seconds:1800,
    staging_quote_expires_at:now+600,quote_expires_at:now+600,estimated_staging_cost_microusd:10000,
    estimated_provider_cost_microusd:80000,estimated_total_compute_microusd:90000};
  const update=raw.prepare('UPDATE training_plans SET plan_json=? WHERE id=?');update.run(JSON.stringify(plan),run);
  const reserve=(overrides={})=>claimTrainingDispatch(db,owner,run,run[0].repeat(64),now,30000000,
    auth[run],30000000,{kind:'owner_runpod_stage',source:'owner_selected_training',requestedMicrousd:10000,...overrides});
  assert.equal(await reserve({requestedMicrousd:1}),null);
  for(const change of [{provider:'modal'},{paid:false},{paid_fallback_allowed:true},{estimated_total_compute_microusd:100001},
    {provider_charge_hard_capped:false},{release_bound:false},{funding:null},{funding:{...funded.funding,expires_at:now}},
    {funding:{...funded.funding,automatic_retries:1}},{funding:{...funded.funding,maximum_total_microusd:100001}}]) {
    update.run(JSON.stringify({...plan,...change}),run);assert.equal(await reserve(),null);
  }
  update.run(JSON.stringify(plan),run);
  raw.prepare("UPDATE provider_budget_policies SET per_run_limit_microusd=99999 WHERE provider='runpod_gpu'").run();
  assert.equal(await reserve(),null);
  raw.prepare("UPDATE provider_budget_policies SET per_run_limit_microusd=1000000,monthly_limit_microusd=120000 WHERE provider='runpod_gpu'").run();
  raw.prepare("INSERT INTO provider_budget_reservations VALUES('previous','runpod_gpu','2026-12',30000)").run();
  assert.equal(await reserve(),null);
  raw.prepare("UPDATE provider_budget_policies SET monthly_limit_microusd=NULL WHERE provider='runpod_gpu'").run();
  assert.ok(await reserve());
  assert.equal(raw.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?').get(run).reserved_microusd,10000);
  raw.prepare('UPDATE training_plans SET cleanup_confirmed_at=? WHERE id=?').run(now,run);
  const other='c'.repeat(32);
  update.run(JSON.stringify(plan),other);
  const reserveAgain=()=>claimTrainingDispatch(db,owner,other,'c'.repeat(64),now,30000000,
    auth[other],30000000,{kind:'owner_runpod_stage',source:'owner_selected_training',requestedMicrousd:10000});
  assert.equal(await reserveAgain(),null,'a consumed reservation must not fund another run');
  assert.equal(await reserve(),null);
  assert.equal(raw.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,1);
  update.run(JSON.stringify({...plan,funding:{...plan.funding,evidence_sha256:'8'.repeat(64)}}),other);
  assert.ok(await reserveAgain(),'different funding and a fresh approved run can proceed');
  raw.close();
});

test("missing, stale, or insufficient evidence cannot bypass another unresolved run", async()=>{
  for(const options of [{proof:false},{otherPending:true}]){const {raw,db}=fixture(),a=setup(raw,options),one="b".repeat(32);assert.equal(await attempt(db,one,a[one]),null);assert.equal(raw.prepare("SELECT count(*) n FROM modal_compute_budget_reservations").get().n,1);raw.close();}
  const {raw,db}=fixture(),a=setup(raw),one="b".repeat(32);raw.prepare("UPDATE training_cancelled_stage_admissions SET observed_at=?").run(now-4000);assert.equal(await attempt(db,one,a[one]),null);raw.close();
  const age=fixture(),auth=setup(age.raw),next="b".repeat(32);age.raw.prepare("UPDATE training_plans SET dispatch_claimed_at=? WHERE id=?").run(now-3601,old);assert.equal(await attempt(age.db,next,auth[next]),null);age.raw.close();
  const rollback=fixture(), rollbackAuth=setup(rollback.raw), rollbackRun="b".repeat(32);
  assert.equal(await attempt(rollback.db,rollbackRun,rollbackAuth[rollbackRun],false),null);rollback.raw.close();
});

test("a failed D1 transaction rolls back the new claim and budget reservation",async()=>{
  const {raw,db}=fixture({failAt:2}),a=setup(raw),one="b".repeat(32);await assert.rejects(attempt(db,one,a[one]));
  assert.equal(raw.prepare("SELECT count(*) n FROM training_cancelled_stage_admissions").get().n,1);
  assert.equal(raw.prepare("SELECT dispatch_claimed_at FROM training_plans WHERE id=?").get(one).dispatch_claimed_at,null);
  assert.equal(raw.prepare("SELECT count(*) n FROM modal_compute_budget_reservations").get().n,1);raw.close();
});

test("Kaggle CPU staging reserves the shared Modal budget without enabling Modal GPU", async () => {
  const {raw,db}=fixture(), auth=setup(raw), run="b".repeat(32);
  raw.prepare("DELETE FROM training_plans WHERE id=?").run(old);
  raw.prepare("DELETE FROM modal_compute_budget_reservations WHERE run_id=?").run(old);
  raw.prepare("UPDATE modal_gpu_admission_policy SET admission_enabled=0").run();
  const plan={execution_kind:"owner_selected_python",provider:"kaggle",max_cost_microusd:500000,
    staging_max_cost_microusd:500000,provider_max_cost_microusd:0,paid_fallback_allowed:false};
  const update=raw.prepare("UPDATE training_plans SET plan_json=? WHERE id=?");
  update.run(JSON.stringify(plan),run);
  const reserve=(overrides={})=>claimTrainingDispatch(db,owner,run,run[0].repeat(64),now,30000000,
    auth[run],30000000,{kind:"owner_kaggle_stage",source:"owner_selected_training",requestedMicrousd:500000,...overrides});
  for(const change of [{provider:"modal"},{provider_max_cost_microusd:1},{provider_max_cost_microusd:false},
    {paid_fallback_allowed:true},{paid_fallback_allowed:0},{staging_max_cost_microusd:499999}]) {
    update.run(JSON.stringify({...plan,...change}),run);
    assert.equal(await reserve(),null);
    assert.equal(raw.prepare("SELECT count(*) n FROM modal_compute_budget_reservations").get().n,0);
  }
  update.run(JSON.stringify(plan),run);
  raw.prepare("UPDATE provider_free_policies SET paid_fallback_allowed=1 WHERE provider='kaggle'").run();
  assert.equal(await reserve(),null,"free provider policy must remain enabled without paid fallback");
  raw.prepare("UPDATE provider_free_policies SET paid_fallback_allowed=0 WHERE provider='kaggle'").run();
  assert.equal(await reserve({requestedMicrousd:1}),null, "the reservation must equal the approved staging ceiling");
  assert.ok(await reserve());
  assert.equal(raw.prepare("SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?").get(run).reserved_microusd,500000);
  assert.equal(raw.prepare("SELECT admission_enabled FROM modal_gpu_admission_policy").get().admission_enabled,0);
  assert.equal(await reserve(),null,"a repeated claim cannot create a second stage");
  assert.equal(await claimTrainingDispatch(db,owner,run,run[0].repeat(64),now+1,30000000,
    auth[run],30000000,{kind:"owner_kaggle_stage",source:"owner_selected_training",requestedMicrousd:500000}),null);
  assert.equal(raw.prepare("SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?").get(run).reserved_microusd,
    500000, "a retry in a later second must not release an existing reservation");
  const otherAuth={...auth[run],authorized_by:'other'};
  assert.equal(await claimTrainingDispatch(db,'other',run,run[0].repeat(64),now+2,30000000,
    otherAuth,30000000,{kind:'owner_kaggle_stage',source:'owner_selected_training',requestedMicrousd:500000}),null);
  assert.equal(raw.prepare("SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?").get(run).reserved_microusd,
    500000, "another owner must not release the run reservation");
  raw.close();
});

test("Kaggle stage cannot use the legacy Modal cancelled-stage exception", async () => {
  const {raw,db}=fixture(), auth=setup(raw), run="b".repeat(32);
  const plan={execution_kind:'owner_selected_python',provider:'kaggle',max_cost_microusd:500000,
    staging_max_cost_microusd:500000,provider_max_cost_microusd:0,paid_fallback_allowed:false};
  raw.prepare('UPDATE training_plans SET plan_json=? WHERE id=?').run(JSON.stringify(plan),run);
  assert.equal(await claimTrainingDispatch(db,owner,run,run[0].repeat(64),now,30000000,auth[run],30000000,
    {kind:'owner_kaggle_stage',source:'owner_selected_training',requestedMicrousd:500000,legacyFenceReady:true}),null);
  assert.equal(raw.prepare('SELECT dispatch_claimed_at FROM training_plans WHERE id=?').get(run).dispatch_claimed_at,null);
  assert.equal(raw.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,1);
  raw.close();
});

test('stopped source and fenced sender release only the active lease, retaining budget and cleanup', async () => {
  for (const defect of ['none','disabled','wrong_owner','wrong_commit','sender_created','missing_tombstone','kernel_claim']) {
    const {raw,db}=fixture(), auth=setup(raw,{proof:false}), next='b'.repeat(32), commit='d'.repeat(40), digest='e'.repeat(64);
    raw.exec(`CREATE TABLE owner_kaggle_stage_stops(plan_id TEXT,owner_id TEXT,fingerprint TEXT,source_commit TEXT,observed_at INTEGER);
      CREATE TABLE owner_provider_operation_claims(plan_id TEXT,owner_id TEXT,fingerprint TEXT,operation TEXT,binding_sha256 TEXT,state TEXT,provider_version INTEGER,dataset_id TEXT,dataset_version INTEGER);
      CREATE TABLE owner_kaggle_sandboxes(plan_id TEXT,owner_id TEXT,fingerprint TEXT,operation TEXT,binding_sha256 TEXT,sandbox_id TEXT,stopped_at INTEGER,not_created_at INTEGER);
      CREATE TABLE owner_kaggle_kernel_observations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,binding_sha256 TEXT,provider_version INTEGER,provider_state TEXT,observed_at INTEGER);`);
    raw.prepare('UPDATE training_plans SET plan_json=? WHERE id=?').run(JSON.stringify({provider:'kaggle',commit,max_cost_microusd:500000}),old);
    raw.prepare('INSERT INTO owner_kaggle_stage_stops VALUES(?,?,?,?,?)').run(old,defect==='wrong_owner'?'other':owner,oldFp,defect==='wrong_commit'?'a'.repeat(40):commit,now);
    raw.prepare('INSERT INTO owner_provider_operation_claims VALUES(?,?,?,?,?,?,?,?,?)').run(old,owner,oldFp,'kaggle_dataset_create',digest,'preflight_blocked',null,'user/dataset',null);
    raw.prepare('INSERT INTO owner_kaggle_sandboxes VALUES(?,?,?,?,?,?,?,?)').run(old,owner,oldFp,'kaggle_dataset_create',digest,defect==='sender_created'?'sb-created':null,null,defect==='missing_tombstone'?null:now);
    if(defect==='kernel_claim') raw.prepare('INSERT INTO owner_provider_operation_claims VALUES(?,?,?,?,?,?,?,?,?)').run(old,owner,oldFp,'kaggle_kernel_push',digest,'sending',null,'user/dataset',1);
    const result=await claimTrainingDispatch(db,owner,next,next[0].repeat(64),now,30000000,auth[next],30000000,
      {source:'owner_selected_training',requestedMicrousd:500000,kaggleStoppedFenceReady:defect!=='disabled'});
    assert.equal(Boolean(result),defect==='none',defect);
    assert.equal(raw.prepare('SELECT cleanup_confirmed_at FROM training_plans WHERE id=?').get(old).cleanup_confirmed_at,null);
    assert.equal(raw.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?').get(old).reserved_microusd,500000);
    raw.close();
  }
});

test('a stopped dataset sender and a fenced kernel sender release only the active lease', async () => {
  for (const defect of ['none','dataset_running','dataset_wrong_version','dataset_uncreated','kernel_absent','kernel_created','kernel_missing_tombstone','kernel_wrong_owner','kernel_wrong_dataset','kernel_wrong_version','verifier_missing','verifier_running','verifier_wrong_binding','verifier_stopped']) {
    const {raw,db}=fixture(), auth=setup(raw,{proof:false}), next='b'.repeat(32), commit='d'.repeat(40), digest='e'.repeat(64);
    raw.exec(`CREATE TABLE owner_kaggle_stage_stops(plan_id TEXT,owner_id TEXT,fingerprint TEXT,source_commit TEXT,observed_at INTEGER);
      CREATE TABLE owner_provider_operation_claims(plan_id TEXT,owner_id TEXT,fingerprint TEXT,operation TEXT,binding_sha256 TEXT,state TEXT,provider_version INTEGER,dataset_id TEXT,dataset_version INTEGER);
      CREATE TABLE owner_kaggle_sandboxes(plan_id TEXT,owner_id TEXT,fingerprint TEXT,operation TEXT,binding_sha256 TEXT,sandbox_id TEXT,stopped_at INTEGER,not_created_at INTEGER);
      CREATE TABLE owner_kaggle_kernel_observations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,binding_sha256 TEXT,provider_version INTEGER,provider_state TEXT,observed_at INTEGER);`);
    const large=defect.startsWith('verifier_');
    raw.prepare('UPDATE training_plans SET plan_json=? WHERE id=?').run(JSON.stringify({provider:'kaggle',commit,max_cost_microusd:500000,
      ...(large ? {dataset_verification_runtime_seconds:300} : {})}),old);
    raw.prepare('INSERT INTO owner_kaggle_stage_stops VALUES(?,?,?,?,?)').run(old,owner,oldFp,commit,now);
    const insert=raw.prepare('INSERT INTO owner_provider_operation_claims VALUES(?,?,?,?,?,?,?,?,?)');
    insert.run(old,owner,oldFp,'kaggle_dataset_create',digest,'completed',defect==='dataset_wrong_version'?2:1,'user/dataset',null);
    if(defect!=='kernel_absent') insert.run(old,defect==='kernel_wrong_owner'?'other':owner,oldFp,'kaggle_kernel_push',digest,'preflight_blocked',null,defect==='kernel_wrong_dataset'?'other/dataset':'user/dataset',defect==='kernel_wrong_version'?2:1);
    const sandbox=raw.prepare('INSERT INTO owner_kaggle_sandboxes VALUES(?,?,?,?,?,?,?,?)');
    sandbox.run(old,owner,oldFp,'kaggle_dataset_create',digest,'sb-dataset123',defect==='dataset_running'?null:now,defect==='dataset_uncreated'?now:null);
    sandbox.run(old,defect==='kernel_wrong_owner'?'other':owner,oldFp,'kaggle_kernel_push',digest,defect==='kernel_created'?'sb-kernel123':null,null,defect==='kernel_missing_tombstone'?null:now);
    if (large && defect !== 'verifier_missing') raw.prepare('INSERT INTO owner_kaggle_dataset_verifications VALUES(?,?,?,?,?,?,?,?,?,?,?)')
      .run(old,owner,oldFp,defect==='verifier_wrong_binding'?'f'.repeat(64):digest,'user/dataset',1,
        defect==='verifier_running'?'sending':'verified','sb-verify123',defect==='verifier_running'?null:now,
        defect==='verifier_running'?null:now,null);
    const result=await claimTrainingDispatch(db,owner,next,next[0].repeat(64),now,30000000,auth[next],30000000,
      {source:'owner_selected_training',requestedMicrousd:500000,kaggleStoppedFenceReady:true});
    assert.equal(Boolean(result),defect==='none' || defect==='verifier_stopped',defect);
    assert.equal(raw.prepare('SELECT cleanup_confirmed_at FROM training_plans WHERE id=?').get(old).cleanup_confirmed_at,null);
    assert.equal(raw.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?').get(old).reserved_microusd,500000);
    raw.close();
  }
});

function createKaggleReceipts(raw) {
  raw.exec(`CREATE TABLE owner_kaggle_stage_stops(plan_id TEXT,owner_id TEXT,fingerprint TEXT,source_commit TEXT,observed_at INTEGER);
      CREATE TABLE owner_provider_operation_claims(plan_id TEXT,owner_id TEXT,fingerprint TEXT,operation TEXT,binding_sha256 TEXT,state TEXT,provider_version INTEGER,dataset_id TEXT,dataset_version INTEGER);
      CREATE TABLE owner_kaggle_sandboxes(plan_id TEXT,owner_id TEXT,fingerprint TEXT,operation TEXT,binding_sha256 TEXT,sandbox_id TEXT,stopped_at INTEGER,not_created_at INTEGER);
      CREATE TABLE owner_kaggle_kernel_observations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,binding_sha256 TEXT,provider_version INTEGER,provider_state TEXT,observed_at INTEGER);`);
}

test('a recently observed terminal kernel with stopped senders releases only the active lease', async () => {
  for (const defect of ['none','stale','future','running','wrong_owner','wrong_binding','sender_running','stage_missing','dataset_running','kernel_not_completed',
    'saved','saved_running','saved_wrong_hash','saved_failed','saved_cancel','saved_before_stop']) {
    const {raw,db}=fixture(), auth=setup(raw,{proof:false}), next='b'.repeat(32), commit='d'.repeat(40), digest='e'.repeat(64);
    createKaggleReceipts(raw);
    raw.prepare('UPDATE training_plans SET plan_json=? WHERE id=?').run(JSON.stringify({provider:'kaggle',commit,max_cost_microusd:500000}),old);
    if(defect!=='stage_missing') raw.prepare('INSERT INTO owner_kaggle_stage_stops VALUES(?,?,?,?,?)').run(old,owner,oldFp,commit,now);
    const insert=raw.prepare('INSERT INTO owner_provider_operation_claims VALUES(?,?,?,?,?,?,?,?,?)');
    insert.run(old,owner,oldFp,'kaggle_dataset_create',digest,'completed',1,'user/dataset',null);
    insert.run(old,owner,oldFp,'kaggle_kernel_push',digest,defect==='kernel_not_completed'?'sending':'completed',1,'user/dataset',1);
    const sandbox=raw.prepare('INSERT INTO owner_kaggle_sandboxes VALUES(?,?,?,?,?,?,?,?)');
    sandbox.run(old,owner,oldFp,'kaggle_dataset_create',digest,'sb-dataset123',defect==='dataset_running'?null:now,null);
    sandbox.run(old,owner,oldFp,'kaggle_kernel_push',digest,'sb-kernel123',defect==='sender_running'?null:now,null);
    raw.prepare('INSERT INTO owner_kaggle_kernel_observations VALUES(?,?,?,?,?,?,?)').run(old,defect==='wrong_owner'?'other':owner,oldFp,
      defect==='wrong_binding'?'f'.repeat(64):digest,1,defect==='running'?'running':'complete',defect==='stale'?now-61:defect==='future'?now+1:now);
    if (defect.startsWith('saved')) {
      const result={state:defect==='saved_failed'?'failed':'completed_gpu_unverified',execution_kind:'owner_selected_python',
        exit_code:0,metrics:{sha256:defect==='saved_wrong_hash'?'xx':digest,values:{rows:32}}};
      raw.prepare("UPDATE training_plans SET provider_result_json=?, plan_json=json_set(plan_json,'$.execution_kind','owner_selected_python'),cancel_requested_at=? WHERE id=?")
        .run(JSON.stringify(result),defect==='saved_cancel'?now:null,old);
      raw.prepare("UPDATE owner_kaggle_kernel_observations SET provider_state=?,observed_at=?").run(
        defect==='saved_running'?'running':'complete',now-65);
      raw.prepare('UPDATE owner_kaggle_stage_stops SET observed_at=?').run(now-100);
      raw.prepare('UPDATE owner_kaggle_sandboxes SET stopped_at=?').run(defect==='saved_before_stop'?now:now-70);
    }
    const result=await claimTrainingDispatch(db,owner,next,next[0].repeat(64),now,30000000,auth[next],30000000,
      {source:'owner_selected_training',requestedMicrousd:500000,kaggleStoppedFenceReady:true});
    assert.equal(Boolean(result),defect==='none'||defect==='saved',defect);
    assert.equal(raw.prepare('SELECT cleanup_confirmed_at FROM training_plans WHERE id=?').get(old).cleanup_confirmed_at,null);
    assert.equal(raw.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?').get(old).reserved_microusd,500000);
    raw.close();
  }
});

test('Kaggle requires both live GPU prevention and exact persisted evidence, retaining old reservation',async()=>{
  for(const defect of ['none','proof','adapter','concurrent','fingerprint']){
    const {raw,db}=fixture(), auth=setup(raw,{proof:defect!=='proof',otherPending:defect==='concurrent'}), run='b'.repeat(32);
    const plan={execution_kind:'owner_selected_python',provider:'kaggle',max_cost_microusd:500000,
      staging_max_cost_microusd:500000,provider_max_cost_microusd:0,paid_fallback_allowed:false};
    raw.prepare('UPDATE training_plans SET plan_json=? WHERE id=?').run(JSON.stringify(plan),run);
    if(defect==='fingerprint') raw.prepare('UPDATE training_plans SET fingerprint=? WHERE id=?').run('d'.repeat(64),old);
    const claim=()=>claimTrainingDispatch(db,owner,run,run[0].repeat(64),now,30000000,auth[run],30000000,
      {kind:'owner_kaggle_stage',source:'owner_selected_training',requestedMicrousd:500000,
       cpuLegacyGpuFenceVerified:defect==='adapter'?'true':true});
    assert.equal(Boolean(await claim()),defect==='none',defect);
    assert.equal(await claim(),null);
    assert.equal(raw.prepare('SELECT cleanup_confirmed_at FROM training_plans WHERE id=?').get(old).cleanup_confirmed_at,null);
    assert.equal(raw.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?').get(old).reserved_microusd,500000);
    raw.close();
  }
});

test('recovery skips a fenced run but never hides a different unresolved submission', async () => {
  const {raw}=fixture();
  try {
    setup(raw,{otherPending:true});
    const db={prepare(sql){return {bind(...args){return {first:()=>raw.prepare(sql).get(...args)};}};}};
    const holder=(who,verified)=>findTrainingLeaseHolder(db,who,'b'.repeat(32),now,
      {source:'owner_selected_training',kind:'owner_kaggle_stage',cpuLegacyGpuFenceVerified:verified});
    assert.equal((await holder(owner,false)).id,old);
    assert.equal((await holder(owner,true)).id,'e'.repeat(32));
    assert.equal(await holder('another-owner',true),undefined);
    raw.prepare('UPDATE training_plans SET cleanup_confirmed_at=? WHERE id=?').run(now,'e'.repeat(32));
    assert.equal(await holder(owner,true),undefined);
  } finally { raw.close(); }
});

test('HF claims reserve covered Modal credit atomically and respect the live cancelled-stage fence',async()=>{
  for(const fault of ['none','missing','proof','concurrent','insufficient','amount','overage','absent','quota']){
    const {raw,db}=fixture(), auth=setup(raw,{proof:fault!=='proof',otherPending:fault==='concurrent'});
    const run='b'.repeat(32);
    try {
      raw.exec("UPDATE modal_gpu_admission_policy SET admission_enabled=0");
      if(fault!=='quota')raw.exec("INSERT INTO provider_free_policies VALUES('huggingface_space',0,0)");
      if(fault==='insufficient')raw.exec('UPDATE modal_compute_budget_policy SET monthly_limit_microusd=599999');
      const plan={execution_kind:'owner_selected_python',provider:'huggingface_space',paid_fallback_allowed:false,
        max_cost_microusd:0,provider_max_cost_microusd:0,manifest:{task:'evaluate'},runtime_seconds:30,
        accelerator:'ZeroGPU',control_reservation_microusd:fault==='amount'?200000:100000,
        staging_and_control_cost:'included_modal_credit',additional_charge_cap_microusd:fault==='overage'?1:0};
      raw.prepare('UPDATE training_plans SET plan_json=? WHERE id=?').run(JSON.stringify(plan),run);
      const res={kind:'owner_hf_evaluation',source:'owner_selected_training',cpuLegacyGpuFenceVerified:fault!=='missing',
        controlReservationMicrousd:fault==='absent'?undefined:100000};
      const claim=()=>claimTrainingDispatch(db,owner,run,run[0].repeat(64),now,1000000,auth[run],1000000,res);
      assert.equal(Boolean(await claim()),fault==='none',fault);
      assert.equal(await claim(),null);
      const costs=raw.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?');
      assert.equal(costs.get(run)?.reserved_microusd,fault==='none'?100000:undefined);
      assert.equal(costs.get(old).reserved_microusd,500000);
      assert.equal(raw.prepare('SELECT cleanup_confirmed_at FROM training_plans WHERE id=?').get(old).cleanup_confirmed_at,null);
    } finally {raw.close();}
  }
});

test('RunPod requires authenticated live prevention and matching history, and blocks another unresolved job',async()=>{
  for(const defect of ['none','proof','adapter','concurrent','fingerprint','offline']){
    const {raw,db}=fixture(), auth=setup(raw,{proof:defect!=='proof',otherPending:defect==='concurrent'}), run='b'.repeat(32);
  const plan={...funded,execution_kind:'owner_selected_python',provider:'runpod_gpu',paid:true,paid_fallback_allowed:false,
    max_cost_microusd:100000,staging_hourly_microusd:18000,staging_max_seconds:1800,
    staging_quote_expires_at:now+600,quote_expires_at:now+600,estimated_staging_cost_microusd:10000,
    estimated_provider_cost_microusd:80000,estimated_total_compute_microusd:90000};

    raw.prepare('UPDATE training_plans SET plan_json=? WHERE id=?').run(JSON.stringify(plan),run);
    if(defect==='fingerprint') raw.prepare('UPDATE training_plans SET fingerprint=? WHERE id=?').run('d'.repeat(64),old);
    const env={DB:{prepare(sql){return {bind(id){return {first:()=>raw.prepare(sql).get(id)};}};}}};
    const evidence=await cpuStageLeaseEvidence(env,owner,async(_,id,action)=>{
      if(defect==='offline') throw Error('unavailable');
      if(id!==owner || action!=='experiment_capabilities') return null;
      return {status:'ok',machine_state:{owner_selected_training:{legacy_cancel_gpu_fence_v1:defect==='adapter'?'true':true}}};
    });
    const claim=()=>claimTrainingDispatch(db,owner,run,run[0].repeat(64),now,30000000,auth[run],30000000,
      {kind:'owner_runpod_stage',source:'owner_selected_training',requestedMicrousd:10000,...evidence});
    assert.equal(Boolean(await claim()),defect==='none',defect);
    assert.equal(await claim(),null);
    assert.equal(raw.prepare('SELECT cleanup_confirmed_at FROM training_plans WHERE id=?').get(old).cleanup_confirmed_at,null);
    assert.equal(raw.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?').get(old).reserved_microusd,500000);
    raw.close();
  }
});

test('a pinned uncertain Kaggle sender permits only an independent provider and keeps its reservation',async()=>{
  for(const defect of ['none','evaluation','modal','same_work','kaggle','other_owner','unreviewed','active_sender',
    'unverified_stage','different_binding','other_run','checkpoint','observed','unknown_provider','future']){
    const {raw,db}=fixture(),auth=setup(raw,{proof:false,otherPending:defect==='other_run'});
    try {
      const run='b'.repeat(32),commit='d'.repeat(40),digest='e'.repeat(64);
      const original={execution_kind:'owner_selected_python',provider:'kaggle',commit,
        manifest:{task:'train',entrypoint:'train.py'},max_cost_microusd:500000};
      const plan={...original,provider:({modal:'modal',kaggle:'kaggle',unknown_provider:'other',evaluation:'huggingface_space'})[defect]||'runpod_gpu',
        commit:defect==='same_work'||defect==='evaluation'?commit:'a'.repeat(40),
        manifest:{...original.manifest,task:defect==='evaluation'?'evaluate':'train'},
        ...funded,paid:true,paid_fallback_allowed:false,max_cost_microusd:100000,staging_hourly_microusd:18000,
        staging_max_seconds:1800,staging_quote_expires_at:now+600,quote_expires_at:now+600,
        estimated_staging_cost_microusd:10000,estimated_provider_cost_microusd:80000,estimated_total_compute_microusd:90000};
      if(defect==='checkpoint')plan.checkpoint_source={run_id:old};
      const set=raw.prepare('UPDATE training_plans SET plan_json=? WHERE id=?');
      set.run(JSON.stringify(original),old);set.run(JSON.stringify(plan),run);
      raw.exec(`CREATE TABLE owner_kaggle_stage_stops(plan_id TEXT,owner_id TEXT,fingerprint TEXT,source_commit TEXT,observed_at INTEGER);
        CREATE TABLE owner_provider_operation_claims(plan_id TEXT,owner_id TEXT,fingerprint TEXT,operation TEXT,binding_sha256 TEXT,state TEXT,provider_version INTEGER,dataset_id TEXT,dataset_version INTEGER);
        CREATE TABLE owner_kaggle_sandboxes(plan_id TEXT,owner_id TEXT,fingerprint TEXT,operation TEXT,binding_sha256 TEXT,sandbox_id TEXT,stopped_at INTEGER,not_created_at INTEGER);
        CREATE TABLE owner_kaggle_kernel_observations(plan_id TEXT);`);
      if(defect!=='unverified_stage')raw.prepare('INSERT INTO owner_kaggle_stage_stops VALUES(?,?,?,?,?)')
        .run(old,owner,oldFp,commit,now-10);
      for (const kernel of [false,true]){
        const op=kernel?'kaggle_kernel_push':'kaggle_dataset_create';
        raw.prepare('INSERT INTO owner_provider_operation_claims VALUES(?,?,?,?,?,?,?,?,?)')
          .run(old,owner,oldFp,op,digest,kernel?'sending':'completed',kernel?null:1,'user/dataset',kernel?1:null);
        raw.prepare('INSERT INTO owner_kaggle_sandboxes VALUES(?,?,?,?,?,?,?,?)')
          .run(old,defect==='other_owner'?'other':owner,oldFp,op,defect==='different_binding'?'x':digest,
            'sb-'+op,kernel?(defect==='active_sender'?null:defect==='future'?now+1:now):now-5,null);
      }
      if(defect==='observed')raw.prepare('INSERT INTO owner_kaggle_kernel_observations VALUES(?)').run(old);
      const reservation={source:'owner_selected_training',requestedMicrousd:10000,
        isolatedKaggleFingerprint:defect==='unreviewed'?'1'.repeat(64):oldFp};
      if(plan.provider==='runpod_gpu')reservation.kind='owner_runpod_stage';
      const reader={prepare(sql){return {bind(...args){return {first:()=>raw.prepare(sql).get(...args)};}};}};
      const holder=await findTrainingLeaseHolder(reader,owner,run,now,reservation);
      assert.equal(!holder,['none','evaluation','modal'].includes(defect),defect);
      if(defect==='evaluation'){
        reservation.kind='owner_hf_evaluation';
        raw.exec("INSERT INTO provider_free_policies VALUES('huggingface_space',0,0)");
        Object.assign(plan,{paid:false,max_cost_microusd:0,provider_max_cost_microusd:0,
          accelerator:'ZeroGPU',runtime_seconds:60});
        set.run(JSON.stringify(plan),run);
      }
      const claim=()=>claimTrainingDispatch(db,owner,run,run[0].repeat(64),now,30000000,auth[run],30000000,reservation);
      assert.equal(Boolean(await claim()),['none','modal','evaluation'].includes(defect),defect);
      assert.equal(await claim(),null);
      assert.equal(raw.prepare('SELECT cleanup_confirmed_at FROM training_plans WHERE id=?').get(old).cleanup_confirmed_at,null);
      assert.equal(raw.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?').get(old).reserved_microusd,500000);
    } finally {raw.close();}
  }
});

// Stock SQLite permits a much deeper tree than workerd. Compile the exact
// statements against the migrated schema at the provider's depth limit.
test('all dispatch and history fences fit D1 expression limits together', async t=>{
  const statements=[], id='b'.repeat(32), fp='b'.repeat(64);
  const {raw}=fixture();
  t.after(()=>raw.close());
  const auth=setup(raw)[id];
  const capture={prepare:sql=>({bind:(...values)=>{
    statements.push([sql,values]); return {first:async()=>null};
  }}),batch:async()=>[]};
  for (const kind of ['owner_hf_evaluation','owner_runpod_stage','owner_kaggle_stage',undefined]) {
    for (const [flag,independent] of (kind==='owner_kaggle_stage'
        ? [[true,true],[false,true],[true,false],[false,false],[true,'window'],[false,'window']] : [[true,false],[false,false]])) {
      const reservation={kind,source:'owner_selected_training',requestedMicrousd:100000,
        controlReservationMicrousd:100000,isolatedKaggleFingerprint:'3'.repeat(64),
        cpuLegacyGpuFenceVerified:true,legacyFenceReady:true,kaggleStoppedFenceReady:flag,
        kaggleWaitingEvaluation:JSON.stringify({run:'c'.repeat(32),fingerprint:'c'.repeat(64),
          runpod_gpu:'cuda.py',huggingface_space:'hf.py',until:now+3600}),
        ...(independent?{independentEvaluation:{previous:'a'.repeat(32),until:now+120,json:'{}',fingerprint:fp,
          ...(independent==='window'?{window:{previous:'a'.repeat(32),completed:'8'.repeat(32),issued_at:now,until:now+120}}:{})}}:{})};
      for (const kaggleMountStop of [undefined,JSON.stringify({run:'7'.repeat(32),fingerprint:'7'.repeat(64),
        sandbox:'sb-123456789',image:'im-123456789',observed_at:now,exit_code:80})]){
        await findTrainingLeaseHolder(capture,owner,id,now,{...reservation,kaggleMountStop});
        await claimTrainingDispatch(capture,owner,id,fp,now,1000000,auth,1000000,{...reservation,kaggleMountStop});
      }
    }
  }
  const result=spawnSync('python3',['-c',`
import json,sqlite3,sys,pathlib
db=sqlite3.connect(':memory:',cached_statements=0)
for f in sorted(pathlib.Path('drizzle').glob('*.sql')):
    db.executescript(f.read_text())
db.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH,100)
db.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER,100)
for sql,values in json.load(sys.stdin):
    db.execute('EXPLAIN '+sql,values)
`],{cwd:new URL('../',import.meta.url),input:JSON.stringify(statements),encoding:'utf8'});
  assert.equal(result.status,0,result.stderr);
});

test('a reviewed queue permits only different short files on the same revision without releasing Kaggle', async()=>{
  for (const provider of ['huggingface_space','runpod_gpu']) for (const defect of [
    'ok','pending','missing','expired','mismatched','sender','before_stop','running','stale','future','result',
    'other_lease','same_file','wrong_file','wheel','checkpoint','training','same_provider_sent','different_repo','revision',
    'cancel','not_free','too_long','race','wrong_binding']) {
    const {raw,db}=fixture(),auth=setup(raw,{proof:false,otherPending:defect==='other_lease'});
    try {
      createKaggleReceipts(raw);
      const source='d'.repeat(40),digest='e'.repeat(64),run='b'.repeat(32),hf=provider==='huggingface_space';
      const queued={execution_kind:'owner_selected_python',provider:'kaggle',repository:'owner/repo',commit:source,
        max_cost_microusd:500000,provider_max_cost_microusd:defect==='not_free'?10:0,paid_fallback_allowed:false,
        manifest:{task:'evaluate',entrypoint:'dist.py'}};
      raw.prepare('UPDATE training_plans SET plan_json=?,cancel_requested_at=?,provider_result_json=? WHERE id=?')
        .run(JSON.stringify(queued),defect==='cancel'?now:null,defect==='result'?'{}':null,old);
      raw.prepare('INSERT INTO owner_kaggle_stage_stops VALUES(?,?,?,?,?)').run(old,owner,oldFp,source,now-180);
      for (const [op,data] of [['kaggle_dataset_create',true],['kaggle_kernel_push',false]]) {
        raw.prepare('INSERT INTO owner_provider_operation_claims VALUES(?,?,?,?,?,?,?,?,?)')
          .run(old,owner,oldFp,op,digest,'completed',1,'user/dataset',data?null:1);
        raw.prepare('INSERT INTO owner_kaggle_sandboxes VALUES(?,?,?,?,?,?,?,?)')
          .run(old,owner,oldFp,op,digest,data?'sb-data123':'sb-kernel123',data?now-160:defect==='sender'?null:now-120,null);
      }
      raw.prepare('INSERT INTO owner_kaggle_kernel_observations VALUES(?,?,?,?,?,?,?)')
        .run(old,owner,oldFp,defect==='wrong_binding'?'b'.repeat(64):digest,1,
          defect==='running'?'running':defect==='pending'?'pending':'queued',
          defect==='future'?now+1:defect==='stale'?now-901:defect==='before_stop'?now-125:now-60);
      raw.exec("INSERT INTO provider_free_policies VALUES('huggingface_space',0,0)");
      const file=defect==='same_file'?'dist.py':hf?'tensor.py':'linear.py';
      const plan={execution_kind:'owner_selected_python',provider,paid_fallback_allowed:false,
        repository:defect==='different_repo'?'owner/other':'owner/repo',commit:defect==='revision'?'3'.repeat(40):source,
        manifest:{task:defect==='training'?'train':'evaluate',entrypoint:defect==='wrong_file'?'other.py':file,outputs:['metrics.json']},
        experiment_overlay:{lock_text:defect==='wheel'?'extra':'# no additional wheels\n'},
        ...(defect==='checkpoint'?{checkpoint_source:{run:old}}:{}),runtime_seconds:(hf?30:120)+(defect==='too_long'?1:0),
        ...(hf?{max_cost_microusd:0,provider_max_cost_microusd:0,accelerator:'ZeroGPU',control_reservation_microusd:100000,
          staging_and_control_cost:'included_modal_credit',additional_charge_cap_microusd:0}:
        {...funded,paid:true,max_cost_microusd:100000,staging_hourly_microusd:18000,staging_max_seconds:1800,
          staging_quote_expires_at:now+600,quote_expires_at:now+600,estimated_staging_cost_microusd:10000,
          estimated_provider_cost_microusd:80000,estimated_total_compute_microusd:90000})};
      raw.prepare('UPDATE training_plans SET plan_json=? WHERE id=?').run(JSON.stringify(plan),run);
      if (defect==='same_provider_sent') raw.prepare('UPDATE training_plans SET plan_json=?, dispatch_claimed_at=?,cleanup_confirmed_at=? WHERE id=?')
        .run(JSON.stringify({provider}),now-2,now-1,'c'.repeat(32));
      const reservation={kind:hf?'owner_hf_evaluation':'owner_runpod_stage',source:'owner_selected_training',
        ...(hf?{controlReservationMicrousd:100000}:{requestedMicrousd:10000}),kaggleStoppedFenceReady:true,
        kaggleWaitingEvaluation:defect==='missing'?undefined:JSON.stringify({run:old,until:defect==='expired'?now:now+900,
          runpod_gpu:'linear.py',huggingface_space:'tensor.py',[provider]:file,fingerprint:defect==='mismatched'?digest:oldFp})};
      const reader={prepare:sql=>({bind:(...a)=>({first:()=>raw.prepare(sql).get(...a)})})};
      const canRun=defect==='ok'||defect==='pending';
      assert.equal(!await findTrainingLeaseHolder(reader,owner,run,now,reservation),canRun||defect==='race',defect);
      if(defect==='race') raw.exec("UPDATE owner_kaggle_kernel_observations SET provider_state='running'");
      const dispatch=()=>claimTrainingDispatch(db,owner,run,'b'.repeat(64),now,30000000,auth[run],30000000,reservation);
      assert.equal(Boolean(await dispatch()),canRun,provider+' '+defect);
      assert.equal(await dispatch(),null);
      assert.equal(raw.prepare('SELECT cleanup_confirmed_at FROM training_plans WHERE id=?').get(old).cleanup_confirmed_at,null);
      assert.equal(raw.prepare('SELECT reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?').get(old).reserved_microusd,500000);
    } finally {raw.close();}
  }
});
