import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { sha256Hex } from './sha256.js';
import { verifyOwnerRunpodResult, persistOwnerRunpodResult } from './owner_runpod_result.js';

async function fixture() {
  const sqlite=new DatabaseSync(':memory:');
  sqlite.exec(`CREATE TABLE training_plans(id TEXT,owner_id TEXT,fingerprint TEXT,plan_json TEXT,dispatch_claimed_at INTEGER,
      provider_result_json TEXT,cleanup_confirmed_at INTEGER,provider_observation_json TEXT);
    CREATE TABLE owner_runpod_execution_claims(plan_id TEXT,owner_id TEXT,plan_fingerprint TEXT,worker_fingerprint TEXT,
      owner_binding_sha256 TEXT,claimed_at INTEGER);
    CREATE TABLE owner_runpod_submissions(plan_id TEXT,owner_id TEXT,plan_fingerprint TEXT,worker_fingerprint TEXT,state TEXT,provider_job_id TEXT);
    CREATE TABLE owner_runpod_artifacts(plan_id TEXT,owner_id TEXT,plan_fingerprint TEXT,artifact_id TEXT,path TEXT,sha256 TEXT,size_bytes INTEGER,state TEXT);`);
  const owner='owner',runId='a'.repeat(32),worker='c'.repeat(64),binding=await sha256Hex(owner);
  const plan={provider:'runpod_gpu',execution_kind:'owner_selected_python',manifest:{outputs:['metrics.json','checkpoints']}};
  const json=JSON.stringify(plan),planFingerprint=await sha256Hex(JSON.stringify([owner,json]));
  sqlite.prepare('INSERT INTO training_plans VALUES(?,?,?,?,?,NULL,NULL,NULL)').run(runId,owner,planFingerprint,json,1);
  sqlite.prepare('INSERT INTO owner_runpod_execution_claims VALUES(?,?,?,?,?,?)').run(runId,owner,planFingerprint,worker,binding,2);
  sqlite.prepare('INSERT INTO owner_runpod_submissions VALUES(?,?,?,?,?,?)').run(runId,owner,planFingerprint,worker,'accepted','job_1234');
  const artifacts=[],objects=new Map();
  for (const [path,content] of [['metrics.json','{"loss":0.5}'],['checkpoints/model.pt','weights']]) {
    const bytes=new TextEncoder().encode(content),artifact_id=await sha256Hex(path),sha256=await sha256Hex(bytes);
    const item={artifact_id,path,size_bytes:bytes.length,sha256};artifacts.push(item);
    sqlite.prepare('INSERT INTO owner_runpod_artifacts VALUES(?,?,?,?,?,?,?,?)')
      .run(runId,owner,planFingerprint,artifact_id,path,sha256,bytes.length,'ready');
    objects.set(`runpod/runs/${runId}/${binding}/${artifact_id}/${sha256}`,{bytes,item});
  }
  const DB={prepare(sql){return {bind(...args){return {async first(){return sqlite.prepare(sql).get(...args)||null;},
    async all(){return {results:sqlite.prepare(sql).all(...args)};}};}};}};
  const BUCKET={async get(key,{range}){const obj=objects.get(key);if(!obj) return null;
    const data=obj.bytes.slice(range.offset,range.offset+range.length);
    return {size:obj.bytes.length,range,customMetadata:{run_id:runId,owner_binding_sha256:binding,
      artifact_id:obj.item.artifact_id,sha256:obj.item.sha256},arrayBuffer:async()=>data.buffer};}};
  const job={id:'job_1234',status:'COMPLETED',output:{state:'completed_gpu_unverified',run_id:runId,
    plan_fingerprint:worker,exit_code:0,gpu_used:null,cleanup:'unknown',artifacts,metrics:{loss:0.5},
    output:'untrusted output',output_truncated:false,artifact_transport:'owner_store'}};
  return {sqlite,env:{DB,BUCKET},input:{owner,runId,planFingerprint,job},objects};
}

test('binds a completed owner job to receipts and independently checks metrics bytes',async()=>{
  const f=await fixture();try {
    const result=await verifyOwnerRunpodResult(f.env,f.input);
    assert.equal(result.state,'completed_gpu_unverified');assert.equal(result.gpu_used,null);
    assert.equal(result.cleanup,'unknown');assert.deepEqual(result.metrics.values,{loss:0.5});
    assert.equal(result.artifacts.length,2);assert.equal(Object.hasOwn(result,'output'),false);
    await assert.rejects(verifyOwnerRunpodResult(f.env,{...f.input,owner:'other'}),/RESULT_INVALID/);
    await assert.rejects(verifyOwnerRunpodResult(f.env,{...f.input,job:{...f.input.job,id:'job_wrong'}}),/RESULT_INVALID/);
    assert.equal(await persistOwnerRunpodResult(f.env,f.input),true);
    const persisted=f.sqlite.prepare('SELECT provider_result_json,cleanup_confirmed_at FROM training_plans').get();
    assert.equal(JSON.parse(persisted.provider_result_json).state,'completed_gpu_unverified');
    assert.equal(persisted.cleanup_confirmed_at,null);
    assert.equal(await persistOwnerRunpodResult(f.env,f.input),false);
  } finally {f.sqlite.close();}
});

test('rejects forged GPU claims, unbound artifacts and mismatched metrics bytes',async()=>{
  const f=await fixture();try {
    const output=f.input.job.output;
    await assert.rejects(verifyOwnerRunpodResult(f.env,{...f.input,job:{...f.input.job,output:{...output,gpu_used:true}}}),/RESULT_INVALID/);
    await assert.rejects(verifyOwnerRunpodResult(f.env,{...f.input,job:{...f.input.job,output:{...output,metrics:{loss:0.6}}}}),/RESULT_INVALID/);
    f.sqlite.exec("UPDATE owner_runpod_artifacts SET state='uploading' WHERE path='checkpoints/model.pt'");
    await assert.rejects(verifyOwnerRunpodResult(f.env,f.input),/RESULT_INVALID/);
    f.sqlite.exec("UPDATE owner_runpod_artifacts SET state='ready'");
    const metric=[...f.objects.values()].find(item=>item.item.path==='metrics.json');metric.bytes[8]=57;
    await assert.rejects(verifyOwnerRunpodResult(f.env,f.input),/RESULT_INVALID/);
  } finally {f.sqlite.close();}
});

test('worker SM sample persists separately from GPU attestation and cleanup',async()=>{
  const f=await fixture();
  try {
    const wire=f.input.job.output;
    wire.worker_gpu_observation='arbitrary log';
    await assert.rejects(verifyOwnerRunpodResult(f.env,f.input),/RESULT_INVALID/);
    wire.worker_gpu_observation='descendant_sm_sample';
    assert.equal(await persistOwnerRunpodResult(f.env,f.input),true);
    const row=f.sqlite.prepare('SELECT provider_result_json,cleanup_confirmed_at FROM training_plans').get();
    const result=JSON.parse(row.provider_result_json);
    assert.equal(result.worker_gpu_observation,'descendant_sm_sample');
    assert.equal(result.gpu_used,null);
    assert.equal(result.state,'completed_gpu_unverified');
    assert.equal(row.cleanup_confirmed_at,null);
  } finally {f.sqlite.close();}
});

test('completed transport exposes only bounded diagnostic codes',async()=>{
  const {runpodOutputIssue:issue}=await import('./owner_runpod_result.js');
  for(const reason of ['RUNPOD_GPU_IDENTITY_UNVERIFIED','OWNER_RUNPOD_EXECUTION_FAILED'])
    assert.equal(issue({state:'failed',reason}),reason);
  assert.equal(issue({state:'failed',reason:'private'}),'RUNPOD_WORKER_FAILED');
  assert.equal(issue({state:'blocked',output:'private'}),'RUNPOD_WORKER_BLOCKED');
  assert.equal(issue({state:'timeout'}),'RUNPOD_WORKER_TIMEOUT');
  assert.equal(issue(null),'RUNPOD_RESULT_UNVERIFIED');
  assert.equal(issue({state:'completed_gpu_unverified'}),'RUNPOD_RESULT_UNVERIFIED');
});
