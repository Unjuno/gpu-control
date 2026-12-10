import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import test from "node:test";
import { claimTrainingDispatch } from "./training_dispatch_claim.js";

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
    CREATE TABLE modal_compute_budget_reservations(run_id TEXT PRIMARY KEY,source TEXT,plan_fingerprint TEXT,
      period_key TEXT,reserved_microusd INTEGER,created_at INTEGER);`);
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
  raw.prepare("UPDATE training_plans SET cleanup_confirmed_at=? WHERE id=?").run(now+1,one);
  assert.ok(await attempt(db,two,auth[two]));
  assert.equal(raw.prepare("SELECT count(*) n FROM modal_compute_budget_reservations").get().n,3);
  assert.equal(raw.prepare("SELECT cleanup_confirmed_at FROM training_plans WHERE id=?").get(old).cleanup_confirmed_at,null);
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
