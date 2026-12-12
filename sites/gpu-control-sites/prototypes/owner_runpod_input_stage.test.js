import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { canonicalJson } from '../worker/canonical_json.js';
import { sha256Hex } from '../worker/sha256.js';
import { stageOwnerRunpodInput } from './owner_runpod_input_stage.js';

async function fixture() {
  const sqlite=new DatabaseSync(':memory:');
  sqlite.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,
    cancelled_at INTEGER,cancel_requested_at INTEGER,dispatch_rejection TEXT,provider_result_json TEXT,cleanup_confirmed_at INTEGER);`);
  for (const file of ['0067_owner_runpod_execution_claims.sql','0070_owner_runpod_inputs.sql'])
    sqlite.exec(readFileSync(new URL(`../drizzle/${file}`,import.meta.url),'utf8'));
  const data=new TextEncoder().encode('pinned archive');
  const input={owner:'owner',runId:'a'.repeat(32),planFingerprint:'b'.repeat(64),ownerBindingSha256:'c'.repeat(64),
    kind:'source',sha256:await sha256Hex(data),sizeBytes:data.length,body:data,now:100};
  input.workerPlan={run_id:input.runId,owner_binding_sha256:input.ownerBindingSha256,source_sha256:input.sha256};
  input.workerFingerprint=await sha256Hex(canonicalJson(input.workerPlan));
  sqlite.prepare('INSERT INTO training_plans VALUES(?,?,?,?,NULL,NULL,NULL,NULL,NULL)').run(input.runId,input.owner,
    input.planFingerprint,JSON.stringify({provider:'runpod_gpu',execution_kind:'owner_selected_python'}));
  sqlite.prepare('INSERT INTO owner_runpod_execution_claims VALUES(?,?,?,?,?,?,NULL)').run(input.runId,input.owner,
    input.planFingerprint,input.workerFingerprint,input.ownerBindingSha256,99);
  const db={prepare(sql){return {bind(...args){return {async first(){return sqlite.prepare(sql).get(...args)||null;}};}};}};
  const writes=[];
  const bucket={async put(key,body,options){writes.push({key,body,options});return {size:body.length};}};
  return {sqlite,input,env:{DB:db,BUCKET:bucket},writes};
}

test('stages a bound source once with R2 SHA verification and immutable storage',async()=>{
  const f=await fixture();
  try {
    assert.deepEqual(await stageOwnerRunpodInput(f.env,f.input),
      {kind:'source',sha256:f.input.sha256,size_bytes:f.input.sizeBytes,state:'ready'});
    assert.equal(f.writes.length,1);
    assert.equal(Buffer.from(f.writes[0].options.sha256).toString('hex'),f.input.sha256);
    assert.equal(f.writes[0].options.onlyIf.get('if-none-match'),'*');
    assert.match(f.writes[0].key,/^runpod\/inputs\//);
    await assert.rejects(stageOwnerRunpodInput(f.env,f.input),/RUNPOD_INPUT_RESERVATION_FAILED/);
    assert.equal(f.writes.length,1);
  } finally {f.sqlite.close();}
});

test('rejects source mismatch and ownership mismatch before any write',async()=>{
  const f=await fixture();
  try {
    await assert.rejects(stageOwnerRunpodInput(f.env,{...f.input,sha256:'0'.repeat(64)}),/RUNPOD_INPUT_INVALID/);
    await assert.rejects(stageOwnerRunpodInput(f.env,{...f.input,owner:'other'}),/RUNPOD_INPUT_RESERVATION_FAILED/);
    assert.equal(f.writes.length,0);
  } finally {f.sqlite.close();}
});

test('ambiguous or interrupted writes stay reserved and cannot be overwritten',async()=>{
  const f=await fixture();
  try {
    f.env.BUCKET.put=async()=>{throw new Error('disconnect');};
    await assert.rejects(stageOwnerRunpodInput(f.env,f.input));
    assert.equal(f.sqlite.prepare('SELECT state FROM owner_runpod_inputs').get().state,'uploading');
    await assert.rejects(stageOwnerRunpodInput(f.env,f.input),/RUNPOD_INPUT_RESERVATION_FAILED/);
  } finally {f.sqlite.close();}
});

test('cancelled or already claimed jobs cannot accept staged inputs',async()=>{
  const f=await fixture();
  try {
    f.sqlite.exec('UPDATE training_plans SET cancel_requested_at=99');
    await assert.rejects(stageOwnerRunpodInput(f.env,f.input),/RUNPOD_INPUT_RESERVATION_FAILED/);
    f.sqlite.exec('UPDATE training_plans SET cancel_requested_at=NULL');
    f.sqlite.exec('UPDATE owner_runpod_execution_claims SET claimed_at=100');
    await assert.rejects(stageOwnerRunpodInput(f.env,f.input),/RUNPOD_INPUT_RESERVATION_FAILED/);
    assert.equal(f.writes.length,0);
  } finally {f.sqlite.close();}
});

test('cancellation during a completed upload records the object for cleanup but does not continue',async()=>{
  const f=await fixture();
  try {
    f.env.BUCKET.put=async (_key,body)=>{
      f.sqlite.exec('UPDATE training_plans SET cancel_requested_at=101');
      return {size:body.length};
    };
    await assert.rejects(stageOwnerRunpodInput(f.env,f.input),/RUNPOD_INPUT_PLAN_INACTIVE/);
    assert.equal(f.sqlite.prepare('SELECT state FROM owner_runpod_inputs').get().state,'ready');
  } finally {f.sqlite.close();}
});
