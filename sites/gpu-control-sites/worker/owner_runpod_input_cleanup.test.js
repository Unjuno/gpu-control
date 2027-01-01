import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { sha256Hex } from './sha256.js';
import { cleanupOwnerRunpodInputs } from './owner_runpod_input_cleanup.js';

async function fixture() {
  const raw=new DatabaseSync(':memory:');
  raw.exec(`CREATE TABLE owner_runpod_artifacts(plan_id TEXT);
    CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,
    dispatch_claimed_at INTEGER,provider_result_json TEXT,provider_observation_json TEXT);
    CREATE TABLE owner_runpod_execution_claims(plan_id TEXT,owner_id TEXT,plan_fingerprint TEXT,worker_fingerprint TEXT,claimed_at INTEGER);
    CREATE TABLE owner_runpod_upload_stages(plan_id TEXT,owner_id TEXT,fingerprint TEXT,state TEXT,sandbox_id TEXT,worker_fingerprint TEXT);
    CREATE TABLE owner_runpod_inputs(plan_id TEXT,kind TEXT,owner_id TEXT,plan_fingerprint TEXT,worker_fingerprint TEXT,
      sha256 TEXT,size_bytes INTEGER,state TEXT,PRIMARY KEY(plan_id,kind));`);
  raw.exec(readFileSync(new URL('../drizzle/0071_owner_runpod_input_cleanup.sql',import.meta.url),'utf8'));
  const owner='owner',runId='a'.repeat(32),worker='b'.repeat(64),now=100;
  const json=JSON.stringify({provider:'runpod_gpu',execution_kind:'owner_selected_python'});
  const planFingerprint=await sha256Hex(JSON.stringify([owner,json]));
  const releaseObservation=JSON.stringify({state:'cleanup_pending',provider_terminal_state:'completed',
    empty_since:20,compute_released_at:30,runpod_release_binding:'5'.repeat(64),runpod_terminal_binding:'6'.repeat(64)});
  raw.prepare('INSERT INTO training_plans VALUES(?,?,?,?,?,?,?)').run(runId,owner,planFingerprint,json,1,'{"state":"completed_gpu_unverified"}',releaseObservation);
  raw.prepare('INSERT INTO owner_runpod_execution_claims VALUES(?,?,?,?,?)').run(runId,owner,planFingerprint,worker,2);
  raw.prepare('INSERT INTO owner_runpod_upload_stages VALUES(?,?,?,?,?,?)').run(runId,owner,planFingerprint,'uploaded','sb-12345678',worker);
  const objects=new Map();
  for (const [kind,sha] of [['source','c'.repeat(64)],['wheelhouse','d'.repeat(64)]]) {
    raw.prepare('INSERT INTO owner_runpod_inputs VALUES(?,?,?,?,?,?,?,?)').run(runId,kind,owner,planFingerprint,worker,sha,10,'ready');
    objects.set(`runpod/inputs/${runId}/${worker}/${kind}/${sha}`,{size:10,customMetadata:{run_id:runId,worker_fingerprint:worker,kind,sha256:sha}});
  }
  const DB={prepare(sql){return {bind(...args){return {async first(){return raw.prepare(sql).get(...args)||null;},
    async all(){return {results:raw.prepare(sql).all(...args)};}};}};}};
  const deleted=[];const BUCKET={async head(key){return objects.get(key)||null;},async delete(key){deleted.push(key);objects.delete(key);}};
  return {raw,env:{DB,BUCKET},args:{owner,runId,planFingerprint,now,releaseObservation},objects,deleted};
}
test('removes only bound temporary inputs after verified result and stopped uploader; replay is idempotent',async()=>{
  const f=await fixture();try {
    assert.deepEqual(await cleanupOwnerRunpodInputs(f.env,f.args),{state:'confirmed'});
    assert.deepEqual(await cleanupOwnerRunpodInputs(f.env,f.args),{state:'confirmed'});
    assert.equal(f.deleted.length,2);assert.equal(f.objects.size,0);
    assert.equal(f.raw.prepare("SELECT count(*) n FROM owner_runpod_input_cleanup WHERE state='confirmed'").get().n,2);
    assert.equal(JSON.parse(f.raw.prepare('SELECT provider_result_json FROM training_plans').get().provider_result_json).state,'completed_gpu_unverified');
  } finally {f.raw.close();}
});
test('does not delete without verified result, stopped upload, exact owner, and intact metadata',async()=>{
  for (const defect of ['result','upload','binding','owner','metadata']) {
    const f=await fixture();try {
      if(defect==='result') f.raw.exec('UPDATE training_plans SET provider_result_json=NULL');
      if(defect==='upload') f.raw.exec("UPDATE owner_runpod_upload_stages SET state='bound'");
      if(defect==='binding') f.raw.prepare('UPDATE owner_runpod_upload_stages SET worker_fingerprint=?').run('e'.repeat(64));
      if(defect==='metadata') for(const item of f.objects.values()) item.customMetadata.run_id='wrong';
      const args=defect==='owner'?{...f.args,owner:'other'}:f.args;
      assert.deepEqual(await cleanupOwnerRunpodInputs(f.env,args),{state:'pending'});
      assert.equal(f.deleted.length,0);
    } finally {f.raw.close();}
  }
});
test('reconciles a deletion whose response was lost without touching another key',async()=>{
  const f=await fixture();try {
    let once=true;const original=f.env.BUCKET.delete;
    f.env.BUCKET.delete=async key=>{await original(key);if(once){once=false;throw new Error('connection lost');}};
    await assert.rejects(cleanupOwnerRunpodInputs(f.env,f.args));
    assert.equal(f.deleted.length,1);
    assert.deepEqual(await cleanupOwnerRunpodInputs(f.env,f.args),{state:'confirmed'});
    assert.equal(f.deleted.length,2);
  } finally {f.raw.close();}
});

test('missing, stale and malformed compute receipts never authorize a deletion, even if stored',async()=>{
  const f=await fixture();
  try {
    const valid=JSON.parse(f.args.releaseObservation);
    const cases=[undefined,'{}','broken',...[{state:'running'},{empty_since:-1},{compute_released_at:25},
      {compute_released_at:101},{runpod_terminal_binding:null},{runpod_release_binding:null},
      {provider_terminal_state:'failed'}].map(x=>JSON.stringify({...valid,...x}))];
    for (const releaseObservation of cases) {
      f.raw.prepare('UPDATE training_plans SET provider_observation_json=?').run(releaseObservation??null);
      assert.deepEqual(await cleanupOwnerRunpodInputs(f.env,{...f.args,releaseObservation}),{state:'pending'});
    }
    assert.equal(f.deleted.length,0);
  } finally {f.raw.close();}
});

test('a missing response or a reappearing input prevents cleanup confirmation',async()=>{
  const f=await fixture();
  try {
    const [key,value]=[...f.objects][0];
    const head=f.env.BUCKET.head;
    f.env.BUCKET.head=async()=>undefined;
    assert.deepEqual(await cleanupOwnerRunpodInputs(f.env,f.args),{state:'pending'});
    assert.equal(f.deleted.length,0);
    f.env.BUCKET.head=head;
    assert.deepEqual(await cleanupOwnerRunpodInputs(f.env,f.args),{state:'confirmed'});
    f.objects.set(key,value);
    assert.deepEqual(await cleanupOwnerRunpodInputs(f.env,f.args),{state:'pending'});
    assert.equal(f.deleted.length,2);
  } finally {f.raw.close();}
});
