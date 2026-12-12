import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { claimOwnerRunpodExecution, registerOwnerRunpodExecution } from './owner_runpod_execution_claim.js';

function fixture() {
  const sqlite = new DatabaseSync(':memory:');
  sqlite.exec(`CREATE TABLE training_plans (id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,
    dispatch_claimed_at INTEGER,dispatch_rejection TEXT,cancelled_at INTEGER,cancel_requested_at INTEGER,
    provider_result_json TEXT,cleanup_confirmed_at INTEGER);
    CREATE TABLE training_authorizations (plan_id TEXT,owner_id TEXT,fingerprint TEXT,authorized_by TEXT,
      consumed_at INTEGER,authorized_at INTEGER,expires_at INTEGER);`);
  sqlite.exec(readFileSync(new URL('../drizzle/0067_owner_runpod_execution_claims.sql',import.meta.url),'utf8'));
  const value = { owner:'owner',runId:'a'.repeat(32),planFingerprint:'b'.repeat(64),
    workerFingerprint:'c'.repeat(64),ownerBindingSha256:'d'.repeat(64),now:100 };
  sqlite.prepare('INSERT INTO training_plans VALUES(?,?,?,?,10,NULL,NULL,NULL,NULL,NULL)').run(
    value.runId,value.owner,value.planFingerprint,JSON.stringify({provider:'runpod_gpu',execution_kind:'owner_selected_python'}));
  sqlite.prepare('INSERT INTO training_authorizations VALUES(?,?,?,?,10,9,20)').run(
    value.runId,value.owner,value.planFingerprint,value.owner);
  const db={prepare(sql){return {bind(...args){return {async first(){return sqlite.prepare(sql).get(...args) || null;}};}};}};
  return {sqlite,db,value};
}

test('one owner-bound RunPod worker can claim once, including across retries',async()=>{
  const f=fixture();
  try {
    assert.equal(await registerOwnerRunpodExecution(f.db,f.value),true);
    assert.equal(await registerOwnerRunpodExecution(f.db,f.value),false);
    assert.equal(await registerOwnerRunpodExecution(f.db,{...f.value,workerFingerprint:'e'.repeat(64)}),false);
    const claims=await Promise.all(Array.from({length:8},()=>claimOwnerRunpodExecution(f.db,f.value)));
    assert.equal(claims.filter(Boolean).length,1);
    assert.equal(await claimOwnerRunpodExecution(f.db,{...f.value,now:10000}),false);
  } finally {f.sqlite.close();}
});

test('registration and claim reject mismatched owner, fingerprints, cancellation and unauthorized plans',async()=>{
  const f=fixture();
  try {
    assert.equal(await registerOwnerRunpodExecution(f.db,{...f.value,owner:'other'}),false);
    f.sqlite.exec("UPDATE training_plans SET plan_json='{}'");
    assert.equal(await registerOwnerRunpodExecution(f.db,f.value),false);
    f.sqlite.prepare('UPDATE training_plans SET plan_json=?').run(JSON.stringify({provider:'runpod_gpu',execution_kind:'owner_selected_python'}));
    assert.equal(await registerOwnerRunpodExecution(f.db,f.value),true);
    assert.equal(await claimOwnerRunpodExecution(f.db,{...f.value,workerFingerprint:'e'.repeat(64)}),false);
    assert.equal(await claimOwnerRunpodExecution(f.db,{...f.value,ownerBindingSha256:'e'.repeat(64)}),false);
    f.sqlite.exec("UPDATE training_plans SET plan_json='{}'");
    assert.equal(await claimOwnerRunpodExecution(f.db,f.value),false);
    f.sqlite.prepare('UPDATE training_plans SET plan_json=?').run(JSON.stringify({provider:'runpod_gpu',execution_kind:'owner_selected_python'}));
    f.sqlite.exec('UPDATE training_plans SET cancel_requested_at=101');
    assert.equal(await claimOwnerRunpodExecution(f.db,{...f.value,now:102}),false);
  } finally {f.sqlite.close();}
});
