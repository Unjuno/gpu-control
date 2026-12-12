import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';
import { progressOwnerRunpodDescription } from './owner_runpod_describe.js';

async function fixture() {
  const raw=new DatabaseSync(':memory:');
  raw.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,expires_at INTEGER,
    dispatch_claimed_at INTEGER,cancel_requested_at INTEGER,dispatch_rejection TEXT,cleanup_confirmed_at INTEGER);
    CREATE TABLE training_authorizations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,authorization_id TEXT,authorization_source TEXT,
      authorization_reference TEXT,decision_record_id TEXT,authorized_by TEXT,control_plane_sha TEXT,target_repository TEXT,target_sha TEXT,
      image_digest TEXT,provider TEXT,provider_resource_id TEXT,gpu_count INTEGER,runtime_seconds INTEGER,max_cost_microusd INTEGER,
      authorized_at INTEGER,expires_at INTEGER,consumed_at INTEGER);
    CREATE TABLE modal_compute_budget_reservations(run_id TEXT,source TEXT,plan_fingerprint TEXT,reserved_microusd INTEGER);
    CREATE TABLE owner_kaggle_status_limits(scope TEXT PRIMARY KEY,window_started_at INTEGER,last_checked_at INTEGER,call_count INTEGER);`);
  for(const file of ['0074_owner_runpod_source_stages.sql','0075_owner_runpod_input_descriptions.sql'])
    raw.exec(readFileSync(new URL('../drizzle/'+file,import.meta.url),'utf8'));
  const owner='owner',runId='a'.repeat(32),now=1000,plan={provider:'runpod_gpu',execution_kind:'owner_selected_python',
    repository:'owner/model',commit:'b'.repeat(40),manifest_sha256:'c'.repeat(64),lock_sha256:'d'.repeat(64),
    dependencies_lock:'requirements.lock',command:['python','train.py'],estimated_staging_cost_microusd:1000,
    staging_quote_expires_at:3000};
  const saved=JSON.stringify(plan),fp=await sha256Hex(JSON.stringify([owner,saved]));
  raw.prepare('INSERT INTO training_plans VALUES(?,?,?,?,?,?,?,?,?)').run(runId,owner,fp,saved,1200,900,null,null,null);
  raw.prepare(`INSERT INTO training_authorizations(plan_id,owner_id,fingerprint,authorized_by,authorization_source,
    authorization_id,authorization_reference,control_plane_sha,decision_record_id,authorized_at,expires_at,consumed_at)
    VALUES(?,?,?,?,?,?,?,?,?,?,?,?)`).run(runId,owner,fp,owner,'chatgpt_mcp_write_confirmation','a'.repeat(32),
      'b'.repeat(64),'c'.repeat(40),`training-plan:${runId}:${fp}`,890,1100,900);
  raw.prepare('INSERT INTO modal_compute_budget_reservations VALUES(?,?,?,?)').run(runId,'owner_selected_training',fp,1000);
  const binding={commit:plan.commit,manifest_sha256:plan.manifest_sha256,lock_sha256:plan.lock_sha256,
    dependencies_lock:plan.dependencies_lock,entrypoint:'train.py',wheelhouse_sha256:'e'.repeat(64),wheelhouse_packages:1,wheelhouse_bytes:100};
  raw.prepare('INSERT INTO owner_runpod_source_stages VALUES(?,?,?,?,?,?,?)').run(runId,owner,fp,plan.commit,'sb-source123',canonicalJson(binding),950);
  const DB={prepare(sql){return {bind(...values){return {async first(){return raw.prepare(sql).get(...values)||null;},
    async run(){const r=raw.prepare(sql).run(...values);return {meta:{changes:Number(r.changes)}};}};}};}};
  const metadata={repository:plan.repository,commit:plan.commit,manifest_sha256:plan.manifest_sha256,lock_sha256:plan.lock_sha256,
    wheelhouse_digest:binding.wheelhouse_sha256,source:{sha256:'f'.repeat(64),size_bytes:200},
    wheelhouse:{sha256:'1'.repeat(64),size_bytes:150}};
  const receipt={state:'staging',phase:'inputs_described',input_metadata:metadata,
    stage_stop:{sandbox_id:'sb-describe123',commit:plan.commit,exit_code:0}};
  return {raw,env:{DB},args:{owner,runId,planFingerprint:fp,now},receipt};
}

test('source input is described once and an interrupted start is recovered by the same claim',async()=>{
  const f=await fixture(),calls=[];
  try {
    const delegate=async(_env,_owner,tool)=>{calls.push(tool);if(tool==='training_submit') throw Error('lost response');return f.receipt;};
    assert.deepEqual(await progressOwnerRunpodDescription(f.env,{...f.args,delegate}),{state:'uncertain'});
    assert.deepEqual(await progressOwnerRunpodDescription(f.env,{...f.args,delegate}),{state:'described'});
    assert.deepEqual(await progressOwnerRunpodDescription(f.env,{...f.args,delegate}),{state:'described'});
    assert.deepEqual(calls,['training_submit','training_status']);
    assert.equal(f.raw.prepare('SELECT state FROM owner_runpod_input_descriptions').get().state,'described');
  } finally {f.raw.close();}
});

test('missing budget or a mismatched metadata receipt cannot advance to described',async()=>{
  for(const defect of ['budget','metadata']) {
    const f=await fixture();let calls=0;
    try {
      if(defect==='budget') f.raw.exec('DELETE FROM modal_compute_budget_reservations');
      const receipt=structuredClone(f.receipt);if(defect==='metadata') receipt.input_metadata.commit='0'.repeat(40);
      const delegate=async(_env,_owner,tool)=>{calls++;return tool==='training_submit'?{state:'preparing'}:receipt;};
      const first=await progressOwnerRunpodDescription(f.env,{...f.args,delegate});
      if(defect==='budget') {assert.equal(first.state,'uncertain');assert.equal(calls,0);}
      else {assert.equal(first.state,'describing');await assert.rejects(progressOwnerRunpodDescription(f.env,{...f.args,delegate}),/DESCRIBE_INVALID/);}
      assert.equal(f.raw.prepare("SELECT count(*) n FROM owner_runpod_input_descriptions WHERE state='described'").get().n,0);
    } finally {f.raw.close();}
  }
});

test('a consumed authorization continues after its initial expiry only within the bounded preparation window',async()=>{
  for(const now of [1250,2700]) {
    const f=await fixture();let calls=0;
    try {
      const delegate=async(_env,_owner,tool,args)=>{calls++;assert.equal(tool,'training_submit');
        assert.equal(args.authorization_dispatch_at,900);return {state:'preparing'};};
      const value=await progressOwnerRunpodDescription(f.env,{...f.args,now,delegate});
      assert.equal(value.state,now===1250?'describing':'uncertain');
      assert.equal(calls,now===1250?1:0);
    } finally {f.raw.close();}
  }
});
