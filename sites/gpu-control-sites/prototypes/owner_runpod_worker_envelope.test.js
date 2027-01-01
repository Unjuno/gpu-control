import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { sha256Hex } from '../worker/sha256.js';
import { prepareOwnerRunpodWorkerEnvelope } from '../worker/owner_runpod_worker_envelope.js';

async function fixture() {
  const sqlite=new DatabaseSync(':memory:');
  sqlite.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,
    expires_at INTEGER,dispatch_claimed_at INTEGER,dispatch_rejection TEXT,cancelled_at INTEGER,
    cancel_requested_at INTEGER,provider_result_json TEXT,cleanup_confirmed_at INTEGER);
    CREATE TABLE training_authorizations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,authorized_by TEXT,
      consumed_at INTEGER,authorized_at INTEGER,expires_at INTEGER);`);
  for(const file of ['0067_owner_runpod_execution_claims.sql','0068_owner_runpod_claim_credentials.sql','0070_owner_runpod_inputs.sql'])
    sqlite.exec(readFileSync(new URL(`../drizzle/${file}`,import.meta.url),'utf8'));
  const plan={execution_kind:'owner_selected_python',provider:'runpod_gpu',repository:'Unjuno/model',commit:'a'.repeat(40),
    manifest_sha256:'b'.repeat(64),lock_sha256:'c'.repeat(64),dependencies_lock:'requirements.lock',gpu_profile:'T4',
    runtime_seconds:120,max_cost_microusd:10000,image_digest:'sha256:'+'d'.repeat(64),
    manifest:{schema_version:1,task:'train',python_version:'3.12',entrypoint:'train.py',dependencies_lock:'requirements.lock',
      arguments:['--steps','5'],outputs:['metrics.json','checkpoints'],gpu_profiles:['T4']}};
  const owner='owner',runId='f'.repeat(32),json=JSON.stringify(plan),planFingerprint=await sha256Hex(JSON.stringify([owner,json]));
  sqlite.prepare('INSERT INTO training_plans VALUES(?,?,?,?,200,100,NULL,NULL,NULL,NULL,NULL)').run(runId,owner,planFingerprint,json);
  sqlite.prepare('INSERT INTO training_authorizations VALUES(?,?,?,?,100,99,150)').run(runId,owner,planFingerprint,owner);
  const db={prepare(sql){return {bind(...args){return {async first(){return sqlite.prepare(sql).get(...args)||null;}};}};}};
  const writes=[];
  const env={DB:db,RUNPOD_STATE_KEY_B64:Buffer.alloc(32,8).toString('base64'),BUCKET:{
    async put(key,body,options){writes.push({key,body,options});return {size:body.length};}}};
  const source=new TextEncoder().encode('source'),wheelhouse=new TextEncoder().encode('wheelhouse');
  const staged={repository:plan.repository,commit:plan.commit,manifest_sha256:plan.manifest_sha256,lock_sha256:plan.lock_sha256,
    wheelhouse_digest:'e'.repeat(64),source:{sha256:await sha256Hex(source),size_bytes:source.length,body:source},
    wheelhouse:{sha256:await sha256Hex(wheelhouse),size_bytes:wheelhouse.length,body:wheelhouse}};
  return {sqlite,env,plan,runId,owner,planFingerprint,staged,writes,now:110};
}

test('authorized exact plan is bound to two immutable staged inputs and one callback key',async()=>{
  const f=await fixture();
  try {
    const payload=await prepareOwnerRunpodWorkerEnvelope(f.env,f);
    assert.equal(payload.staged_inputs,true);
    assert.equal(payload.plan.commit,f.plan.commit);
    assert.equal(payload.plan.source_sha256,f.staged.source.sha256);
    assert.equal(payload.plan.wheelhouse_sha256,f.staged.wheelhouse_digest);
    assert.equal(Buffer.from(payload.callback_key_b64,'base64').length,32);
    assert.equal(f.writes.length,2);
    assert.deepEqual(f.sqlite.prepare('SELECT kind,state FROM owner_runpod_inputs ORDER BY kind').all().map(x=>({...x})),
      [{kind:'source',state:'ready'},{kind:'wheelhouse',state:'ready'}]);
    assert.equal(JSON.stringify(f.sqlite.prepare('SELECT * FROM owner_runpod_claim_credentials').get()).includes(payload.callback_key_b64),false);
    await assert.rejects(prepareOwnerRunpodWorkerEnvelope(f.env,f),/RUNPOD_WORKER_CLAIM_BINDING_FAILED/);
    assert.equal(f.writes.length,2);
  } finally {f.sqlite.close();}
});

test('mismatched source or unauthorized owner cannot create a worker binding',async()=>{
  const f=await fixture();
  try {
    await assert.rejects(prepareOwnerRunpodWorkerEnvelope(f.env,{...f,staged:{...f.staged,commit:'0'.repeat(40)}}),/RUNPOD_WORKER_PLAN_INVALID/);
    await assert.rejects(prepareOwnerRunpodWorkerEnvelope(f.env,{...f,owner:'other'}),/RUNPOD_WORKER_PLAN_INVALID/);
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM owner_runpod_execution_claims').get().n,0);
    assert.equal(f.writes.length,0);
  } finally {f.sqlite.close();}
});

test('external staging binds the worker before upload and does not pretend inputs are ready',async()=>{
  const f=await fixture();
  try {
    const staged={...f.staged,source:{...f.staged.source,body:undefined},wheelhouse:{...f.staged.wheelhouse,body:undefined}};
    const envelope=await prepareOwnerRunpodWorkerEnvelope(f.env,{...f,staged,externalStaging:true});
    assert.equal(envelope.staged_inputs,false);assert.equal(f.writes.length,0);
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM owner_runpod_inputs').get().n,0);
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM owner_runpod_execution_claims').get().n,1);
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM owner_runpod_claim_credentials').get().n,1);
  } finally {f.sqlite.close();}
});

test('an interrupted input upload leaves the one-run claim reserved',async()=>{
  const f=await fixture();
  try {
    f.env.BUCKET.put=async()=>{throw new Error('connection lost');};
    await assert.rejects(prepareOwnerRunpodWorkerEnvelope(f.env,f));
    assert.equal(f.sqlite.prepare('SELECT state FROM owner_runpod_inputs').get().state,'uploading');
    await assert.rejects(prepareOwnerRunpodWorkerEnvelope(f.env,f),/RUNPOD_WORKER_CLAIM_BINDING_FAILED/);
  } finally {f.sqlite.close();}
});
