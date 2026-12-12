import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { sha256Hex } from './sha256.js';
import { observeOwnerRunpodSource } from './owner_runpod_source_status.js';

async function fixture() {
  const raw=new DatabaseSync(':memory:');
  raw.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,
    dispatch_claimed_at INTEGER,dispatch_rejection TEXT,cancel_requested_at INTEGER,cleanup_confirmed_at INTEGER);
    CREATE TABLE owner_kaggle_status_limits(scope TEXT PRIMARY KEY,window_started_at INTEGER,last_checked_at INTEGER,call_count INTEGER);`);
  raw.exec(readFileSync(new URL('../drizzle/0074_owner_runpod_source_stages.sql',import.meta.url),'utf8'));
  const owner='owner',runId='a'.repeat(32),now=1000;
  const plan={provider:'runpod_gpu',execution_kind:'owner_selected_python',repository:'owner/model',commit:'b'.repeat(40),
    manifest_sha256:'c'.repeat(64),lock_sha256:'d'.repeat(64),dependencies_lock:'requirements.lock',command:['python','train.py']};
  const saved=JSON.stringify(plan),fingerprint=await sha256Hex(JSON.stringify([owner,saved]));
  raw.prepare('INSERT INTO training_plans VALUES(?,?,?,?,?,?,?,?)').run(runId,owner,fingerprint,saved,900,null,null,null);
  const DB={prepare(sql){return {bind(...values){return {async first(){return raw.prepare(sql).get(...values)||null;},
    async run(){const r=raw.prepare(sql).run(...values);return {meta:{changes:Number(r.changes)}};}};}};}};
  const binding={commit:plan.commit,manifest_sha256:plan.manifest_sha256,lock_sha256:plan.lock_sha256,
    dependencies_lock:plan.dependencies_lock,entrypoint:'train.py',wheelhouse_sha256:'e'.repeat(64),wheelhouse_packages:1,wheelhouse_bytes:100};
  const receipt={state:'staging',phase:'source_ready',stage_binding:binding,
    stage_stop:{sandbox_id:'sb-12345678',commit:plan.commit,exit_code:0}};
  return {raw,env:{DB},args:{owner,runId,planFingerprint:fingerprint,now},plan,saved,receipt};
}

test('one authenticated stopped source receipt is saved and read again without another adapter call',async()=>{
  const f=await fixture();let calls=0;
  try {
    const delegate=async(_env,owner,tool,args)=>{calls++;assert.equal(owner,f.args.owner);assert.equal(tool,'training_status');
      assert.equal(args.saved_plan_json,f.saved);return f.receipt;};
    assert.deepEqual(await observeOwnerRunpodSource(f.env,{...f.args,delegate}),{state:'source_ready'});
    assert.deepEqual(await observeOwnerRunpodSource(f.env,{...f.args,delegate}),{state:'source_ready'});
    assert.equal(calls,1);assert.equal(f.raw.prepare('SELECT count(*) n FROM owner_runpod_source_stages').get().n,1);
    assert.equal(f.raw.prepare('SELECT cleanup_confirmed_at FROM training_plans').get().cleanup_confirmed_at,null);
  } finally {f.raw.close();}
});

test('wrong binding, missing stop proof, or cancellation cannot become a durable ready receipt',async()=>{
  for(const defect of ['binding','stop','cancel']) {
    const f=await fixture();
    try {
      const receipt=structuredClone(f.receipt);
      if(defect==='binding') receipt.stage_binding.commit='0'.repeat(40);
      if(defect==='stop') delete receipt.stage_stop;
      const delegate=async()=>{if(defect==='cancel') f.raw.exec('UPDATE training_plans SET cancel_requested_at=1000');return receipt;};
      if(defect==='cancel') assert.deepEqual(await observeOwnerRunpodSource(f.env,{...f.args,delegate}),{state:'uncertain'});
      else await assert.rejects(observeOwnerRunpodSource(f.env,{...f.args,delegate}),/SOURCE_STATUS_INVALID/);
      assert.equal(f.raw.prepare('SELECT count(*) n FROM owner_runpod_source_stages').get().n,0);
    } finally {f.raw.close();}
  }
});
