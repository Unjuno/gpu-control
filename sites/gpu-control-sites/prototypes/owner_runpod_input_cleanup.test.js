import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { reconcileOwnerRunpodInputCleanup } from './owner_runpod_input_cleanup.js';

function fixture() {
  const sqlite=new DatabaseSync(':memory:');
  sqlite.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,
    cleanup_confirmed_at INTEGER,provider_result_json TEXT,cancelled_at INTEGER,dispatch_rejection TEXT);`);
  for(const file of ['0067_owner_runpod_execution_claims.sql','0070_owner_runpod_inputs.sql','0071_owner_runpod_input_cleanup.sql'])
    sqlite.exec(readFileSync(new URL(`../drizzle/${file}`,import.meta.url),'utf8'));
  const input={owner:'owner',runId:'a'.repeat(32),planFingerprint:'b'.repeat(64),kind:'source',now:100};
  const worker='c'.repeat(64),ownerBinding='d'.repeat(64),digest='e'.repeat(64);
  sqlite.prepare('INSERT INTO training_plans VALUES(?,?,?,?,99,?,NULL,NULL)').run(input.runId,input.owner,input.planFingerprint,
    JSON.stringify({provider:'runpod_gpu'}),'{}');
  sqlite.prepare('INSERT INTO owner_runpod_execution_claims VALUES(?,?,?,?,?,?,?)').run(input.runId,input.owner,input.planFingerprint,worker,ownerBinding,10,11);
  sqlite.prepare(`INSERT INTO owner_runpod_inputs VALUES(?,?,?,?,?,?,?,'ready',?)`).run(input.runId,input.owner,input.planFingerprint,worker,'source',digest,3,12);
  const db={prepare(sql){return {bind(...args){return {
    async first(){return sqlite.prepare(sql).get(...args)||null;},async run(){return sqlite.prepare(sql).run(...args);}};}};}};
  let object={size:3,customMetadata:{run_id:input.runId,worker_fingerprint:worker,kind:'source',sha256:digest}};
  let deletes=0;
  const env={DB:db,BUCKET:{async get(){return object;},async delete(){deletes++;object=null;}}};
  return {sqlite,input,env,deletes:()=>deletes,setObject:value=>{object=value;}};
}

test('confirmed terminal run deletes only its bound object and records verified absence',async()=>{
  const f=fixture();try {
    assert.deepEqual(await reconcileOwnerRunpodInputCleanup(f.env,f.input),{state:'confirmed',kind:'source'});
    assert.equal(f.deletes(),1);
    assert.equal(f.sqlite.prepare('SELECT state FROM owner_runpod_input_cleanup').get().state,'confirmed');
    assert.deepEqual(await reconcileOwnerRunpodInputCleanup(f.env,f.input),{state:'confirmed',kind:'source'});
    assert.equal(f.deletes(),1);
  } finally {f.sqlite.close();}
});

test('active runs, other owners, and uncertain in-flight writers cannot delete',async()=>{
  const f=fixture();try {
    f.sqlite.exec('UPDATE training_plans SET cleanup_confirmed_at=NULL');
    await assert.rejects(reconcileOwnerRunpodInputCleanup(f.env,f.input),/NOT_READY/);
    f.sqlite.exec('UPDATE training_plans SET cleanup_confirmed_at=99');
    await assert.rejects(reconcileOwnerRunpodInputCleanup(f.env,{...f.input,owner:'other'}),/NOT_READY/);
    f.sqlite.exec("UPDATE owner_runpod_inputs SET state='uploading'");
    await assert.rejects(reconcileOwnerRunpodInputCleanup(f.env,f.input),/WRITER_STATE_UNCERTAIN/);
    assert.equal(f.deletes(),0);
  } finally {f.sqlite.close();}
});

test('object identity mismatch refuses deletion and keeps the receipt uncertain',async()=>{
  const f=fixture();try {
    f.setObject({size:3,customMetadata:{run_id:'wrong'}});
    await assert.rejects(reconcileOwnerRunpodInputCleanup(f.env,f.input),/MISMATCH/);
    assert.equal(f.deletes(),0);
    assert.equal(f.sqlite.prepare('SELECT state FROM owner_runpod_input_cleanup').get().state,'deleting');
  } finally {f.sqlite.close();}
});
