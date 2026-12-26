import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { sha256Hex } from './sha256.js';
import { loadOwnerHfExecutionContext } from './owner_hf_execution_context.js';

async function fixture() {
  const sql=new DatabaseSync(':memory:');
  sql.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,expires_at INTEGER,dispatch_claimed_at INTEGER,dispatch_rejection TEXT);
    CREATE TABLE training_authorizations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,authorization_id TEXT,authorization_reference TEXT,authorization_source TEXT,authorized_by TEXT,control_plane_sha TEXT,decision_record_id TEXT,target_repository TEXT,target_sha TEXT,image_digest TEXT,provider TEXT,provider_resource_id TEXT,gpu_count INTEGER,runtime_seconds INTEGER,max_cost_microusd INTEGER,authorized_at INTEGER,expires_at INTEGER,consumed_at INTEGER);`);
  const owner='owner',run='a'.repeat(32),plan={provider:'huggingface_space',execution_kind:'owner_selected_python',
    manifest:{task:'evaluate'},paid_fallback_allowed:false,provider_max_cost_microusd:0,repository:'owner/project',
    commit:'b'.repeat(40),control_plane_sha:'c'.repeat(40),image_digest:'reviewed-image',provider_resource_id:'private-space',
    gpu_count:1,runtime_seconds:60,max_cost_microusd:100000};
  const json=JSON.stringify(plan),fingerprint=await sha256Hex(JSON.stringify([owner,json]));
  sql.prepare('INSERT INTO training_plans VALUES(?,?,?,?,?,?,?)').run(run,owner,fingerprint,json,300,200,null);
  sql.prepare('INSERT INTO training_authorizations VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)').run(run,owner,fingerprint,'e'.repeat(32),'f'.repeat(64),
    'chatgpt_mcp_write_confirmation',owner,plan.control_plane_sha,`training-plan:${run}:${fingerprint}`,
    plan.repository,plan.commit,plan.image_digest,plan.provider,plan.provider_resource_id,1,60,100000,100,250,200);
  const db={prepare(query){return {bind(...args){return {async first(){return sql.prepare(query).get(...args) || null;}};}};}};
  return {sql,db,owner,run,plan,json,fingerprint};
}

test('HF context binds the consumed authorization to owner, exact saved plan and run',async()=>{
  const f=await fixture();
  try {
    const result=await loadOwnerHfExecutionContext(f.db,f.owner,f.run,f.fingerprint);
    assert.equal(result.saved_plan_json,f.json);
    assert.deepEqual(result.approved_plan,{...f.plan,run_id:f.run});
    assert.equal(result.owner,f.owner);
    await assert.rejects(loadOwnerHfExecutionContext(f.db,'other',f.run,f.fingerprint),/RUN_NOT_FOUND/);
    await assert.rejects(loadOwnerHfExecutionContext(f.db,f.owner,'b'.repeat(32),f.fingerprint),/RUN_NOT_FOUND/);
    await assert.rejects(loadOwnerHfExecutionContext(f.db,f.owner,f.run,'d'.repeat(64)),/RUN_NOT_FOUND/);
  } finally {f.sql.close();}
});

test('HF context rejects changed plans and missing or mismatched execution authorization',async()=>{
  for (const update of [
    "UPDATE training_plans SET plan_json=replace(plan_json,'owner/project','owner/other')",
    'UPDATE training_plans SET dispatch_claimed_at=NULL',
    "UPDATE training_plans SET dispatch_rejection='blocked'",
    'UPDATE training_authorizations SET consumed_at=NULL',
    'UPDATE training_authorizations SET consumed_at=201',
    'UPDATE training_authorizations SET expires_at=200',
    "UPDATE training_authorizations SET target_sha='wrong'",
    "UPDATE training_authorizations SET provider='kaggle'",
    "UPDATE training_authorizations SET authorized_by='other'",
    "UPDATE training_authorizations SET authorization_reference='bad'",
    'UPDATE training_authorizations SET max_cost_microusd=0',
  ]) {
    const f=await fixture();
    try {f.sql.exec(update);await assert.rejects(loadOwnerHfExecutionContext(f.db,f.owner,f.run,f.fingerprint),/HF_EXECUTION_BINDING_INVALID/);}
    finally {f.sql.close();}
  }
});
