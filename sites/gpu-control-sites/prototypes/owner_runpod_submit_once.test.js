import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { sha256Hex } from '../worker/sha256.js';
import { prepareOwnerRunpodWorkerEnvelope } from './owner_runpod_worker_envelope.js';
import { submitOwnerRunpodOnce } from './owner_runpod_submit_once.js';
import { createOwnerRunpodSender } from './owner_runpod_transport.js';

async function fixture() {
  const sqlite=new DatabaseSync(':memory:');
  sqlite.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,
    expires_at INTEGER,dispatch_claimed_at INTEGER,dispatch_rejection TEXT,cancelled_at INTEGER,
    cancel_requested_at INTEGER,provider_result_json TEXT,cleanup_confirmed_at INTEGER,provider_observation_json TEXT);
    CREATE TABLE training_authorizations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,authorized_by TEXT,
      consumed_at INTEGER,authorized_at INTEGER,expires_at INTEGER);`);
  for (const file of ['0067_owner_runpod_execution_claims.sql','0068_owner_runpod_claim_credentials.sql',
      '0070_owner_runpod_inputs.sql','0072_owner_runpod_submissions.sql','0073_owner_runpod_submission_observation.sql'])
    sqlite.exec(readFileSync(new URL(`../drizzle/${file}`,import.meta.url),'utf8'));
  const owner='owner',runId='f'.repeat(32),endpointId='endpoint_123',now=110;
  const plan={execution_kind:'owner_selected_python',provider:'runpod_gpu',provider_resource_id:endpointId,
    repository:'Unjuno/model',commit:'a'.repeat(40),manifest_sha256:'b'.repeat(64),lock_sha256:'c'.repeat(64),
    dependencies_lock:'requirements.lock',gpu_profile:'T4',runtime_seconds:120,max_cost_microusd:10000,
    image_digest:'sha256:'+'d'.repeat(64),manifest:{schema_version:1,task:'train',python_version:'3.12',
      entrypoint:'train.py',dependencies_lock:'requirements.lock',outputs:['metrics.json','checkpoints'],gpu_profiles:['T4']}};
  const json=JSON.stringify(plan),planFingerprint=await sha256Hex(JSON.stringify([owner,json]));
  sqlite.prepare('INSERT INTO training_plans VALUES(?,?,?,?,200,100,NULL,NULL,NULL,NULL,NULL,NULL)').run(runId,owner,planFingerprint,json);
  sqlite.prepare('INSERT INTO training_authorizations VALUES(?,?,?,?,100,99,150)').run(runId,owner,planFingerprint,owner);
  const db={prepare(sql){return {bind(...args){return {async first(){return sqlite.prepare(sql).get(...args)||null;}};}};}};
  const env={DB:db,RUNPOD_STATE_KEY_B64:Buffer.alloc(32,8).toString('base64'),BUCKET:{async put(_key,body){return {size:body.length};}}};
  const source=new TextEncoder().encode('source'),wheelhouse=new TextEncoder().encode('wheelhouse');
  const staged={repository:plan.repository,commit:plan.commit,manifest_sha256:plan.manifest_sha256,lock_sha256:plan.lock_sha256,
    wheelhouse_digest:'e'.repeat(64),source:{sha256:await sha256Hex(source),size_bytes:source.length,body:source},
    wheelhouse:{sha256:await sha256Hex(wheelhouse),size_bytes:wheelhouse.length,body:wheelhouse}};
  const envelope=await prepareOwnerRunpodWorkerEnvelope(env,{owner,runId,planFingerprint,staged,now});
  return {sqlite,env,input:{owner,runId,planFingerprint,endpointId,envelope,now}};
}

test('one exact owner plan produces only one provider submission',async()=>{
  const f=await fixture();let sends=0;
  try {
    const send=async (endpoint,body)=>{sends++;assert.equal(endpoint,f.input.endpointId);
      assert.equal(body.input.plan.run_id,f.input.runId);return {id:'job_1234',status:'IN_QUEUE'};};
    const results=await Promise.all([submitOwnerRunpodOnce(f.env,{...f.input,send}),submitOwnerRunpodOnce(f.env,{...f.input,send})]);
    assert.deepEqual(results.map(r=>r.state).sort(),['accepted','not_sent']);assert.equal(sends,1);
    assert.equal(f.sqlite.prepare('SELECT state FROM owner_runpod_submissions').get().state,'accepted');
  } finally {f.sqlite.close();}
});

test('lost response is fenced and never automatically retried',async()=>{
  const f=await fixture();let sends=0;
  try {
    const send=async()=>{sends++;throw new Error('response lost');};
    assert.deepEqual(await submitOwnerRunpodOnce(f.env,{...f.input,send}),{state:'uncertain'});
    assert.deepEqual(JSON.parse(f.sqlite.prepare('SELECT provider_observation_json FROM training_plans').get().provider_observation_json),
      {state:'uncertain',observed_at:f.input.now});
    assert.deepEqual(await submitOwnerRunpodOnce(f.env,{...f.input,send}),{state:'not_sent'});
    assert.equal(sends,1);assert.equal(f.sqlite.prepare('SELECT state FROM owner_runpod_submissions').get().state,'sending');
  } finally {f.sqlite.close();}
});

test('claimed plan reaches the owner endpoint once with its bounded worker payload',async()=>{
  const f=await fixture();let calls=0;
  try {
    const config={...f.env,OWNER_RUNPOD_ENDPOINT_ID:f.input.endpointId,
      OWNER_RUNPOD_WORKER_IMAGE:'ghcr.io/unjuno/owner@sha256:'+'d'.repeat(64),
      RUNPOD_API_KEY:'test-secret-with-enough-characters'};
    const send=createOwnerRunpodSender(config,{fetchImpl:async(url,init)=>{
      calls++;assert.equal(url,'https://api.runpod.ai/v2/endpoint_123/run');
      const value=JSON.parse(init.body);assert.equal(value.input.plan.run_id,f.input.runId);
      assert.deepEqual(value.policy,{executionTimeout:120000,ttl:420000});
      return new Response(JSON.stringify({id:'job_1234',status:'IN_QUEUE'}));
    }});
    assert.equal((await submitOwnerRunpodOnce(f.env,{...f.input,send})).state,'accepted');
    assert.equal((await submitOwnerRunpodOnce(f.env,{...f.input,send})).state,'not_sent');
    assert.equal(calls,1);
  } finally {f.sqlite.close();}
});

test('cancelled, wrong endpoint and wrong credential do not submit',async()=>{
  const f=await fixture();let sends=0;const send=async()=>{sends++;return {id:'job_1234',status:'IN_QUEUE'};};
  try {
    const bad={...f.input.envelope,callback_key_b64:Buffer.alloc(32,9).toString('base64')};
    await assert.rejects(submitOwnerRunpodOnce(f.env,{...f.input,envelope:bad,send}),/SUBMISSION_INVALID/);
    assert.deepEqual(await submitOwnerRunpodOnce(f.env,{...f.input,endpointId:'endpoint_other',send}),{state:'not_sent'});
    f.sqlite.exec('UPDATE training_plans SET cancel_requested_at=109');
    await assert.rejects(submitOwnerRunpodOnce(f.env,{...f.input,send}),/SUBMISSION_INVALID/);
    assert.equal(sends,0);
  } finally {f.sqlite.close();}
});
