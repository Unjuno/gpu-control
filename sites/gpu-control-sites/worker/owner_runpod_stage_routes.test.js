import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';
import { storeOwnerRunpodClaimCredential } from './owner_runpod_claim_credentials.js';
import { handleOwnerRunpodStage } from './owner_runpod_stage_routes.js';

async function fixture() {
  const sqlite=new DatabaseSync(':memory:');
  sqlite.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,
    cancelled_at INTEGER,cancel_requested_at INTEGER,dispatch_rejection TEXT,provider_result_json TEXT,cleanup_confirmed_at INTEGER,
    dispatch_claimed_at INTEGER);`);
  for(const file of ['0067_owner_runpod_execution_claims.sql','0068_owner_runpod_claim_credentials.sql','0070_owner_runpod_inputs.sql'])
    sqlite.exec(readFileSync(new URL(`../drizzle/${file}`,import.meta.url),'utf8'));
  const owner='owner',runId='a'.repeat(32),planFingerprint='b'.repeat(64),ownerBindingSha256=await sha256Hex(owner),now=100;
  const bytes=new TextEncoder().encode('source fixture'),sha256=await sha256Hex(bytes);
  const workerPlan={run_id:runId,owner_binding_sha256:ownerBindingSha256,source_sha256:sha256};
  const workerFingerprint=await sha256Hex(canonicalJson(workerPlan)),key=new Uint8Array(32).fill(7),stateKey=Buffer.alloc(32,8).toString('base64');
  sqlite.prepare('INSERT INTO training_plans VALUES(?,?,?,?,NULL,NULL,NULL,NULL,NULL,10)').run(runId,owner,planFingerprint,
    JSON.stringify({provider:'runpod_gpu',execution_kind:'owner_selected_python',runtime_seconds:120}));
  sqlite.prepare('INSERT INTO owner_runpod_execution_claims VALUES(?,?,?,?,?,?,NULL)').run(runId,owner,planFingerprint,workerFingerprint,ownerBindingSha256,90);
  const db={prepare(sql){return {bind(...args){return {async first(){return sqlite.prepare(sql).get(...args)||null;}};}};}};
  assert.equal(await storeOwnerRunpodClaimCredential(db,{owner,runId,planFingerprint,workerFingerprint,ownerBindingSha256,
    keyId:'d'.repeat(32),keyBytes:key,stateKey,now,expiresAt:200}),true);
  let writes=0;
  const env={DB:db,RUNPOD_STATE_KEY_B64:stateKey,OWNER_RUNPOD_STAGE_ENABLED:'true',BUCKET:{async put(_key,stream,options){
    writes++;const received=new Uint8Array(await new Response(stream).arrayBuffer());
    assert.equal(await sha256Hex(received),Buffer.from(options.sha256).toString('hex'));return {size:received.length};}}};
  return {sqlite,owner,runId,ownerBindingSha256,workerFingerprint,workerPlan,key,bytes,sha256,now,env,writes:()=>writes};
}
async function makeRequest(f,overrides={}) {
  const body={run_id:f.runId,worker_fingerprint:f.workerFingerprint,owner_binding_sha256:f.ownerBindingSha256,
    worker_plan:f.workerPlan,kind:'source',size_bytes:f.bytes.length,sha256:f.sha256,issued_at:f.now,...overrides};
  const message=['gpu-control/runpod-owner-stage/v1',body.run_id,body.worker_fingerprint,body.owner_binding_sha256,
    body.kind,String(body.size_bytes),body.sha256,String(body.issued_at)].join('\n');
  const key=await crypto.subtle.importKey('raw',f.key,{name:'HMAC',hash:'SHA-256'},false,['sign']);
  body.signature=Buffer.from(await crypto.subtle.sign('HMAC',key,new TextEncoder().encode(message))).toString('hex');
  return new Request('https://example.test/internal/runpod/owner-stage',{method:'POST',headers:{
    'content-type':'application/octet-stream','content-length':String(f.bytes.length),
    'x-gpu-control-stage':Buffer.from(JSON.stringify(body)).toString('base64url')},body:f.bytes});
}

test('authenticated staged input is streamed once and bound to the owner plan',async()=>{
  const f=await fixture();try {
    const result=await handleOwnerRunpodStage(await makeRequest(f),f.env,100);
    assert.equal(result.status,200);assert.equal((await result.json()).accepted,true);assert.equal(f.writes(),1);
    assert.equal(f.sqlite.prepare('SELECT state FROM owner_runpod_inputs').get().state,'ready');
    assert.equal((await handleOwnerRunpodStage(await makeRequest(f),f.env,100)).status,503);assert.equal(f.writes(),1);
  } finally {f.sqlite.close();}
});

test('disabled endpoint, wrong binding, stale signature, and cancelled plan never write',async()=>{
  const f=await fixture();try {
    assert.equal((await handleOwnerRunpodStage(await makeRequest(f),{...f.env,OWNER_RUNPOD_STAGE_ENABLED:'false'},100)).status,404);
    assert.equal((await handleOwnerRunpodStage(await makeRequest(f,{owner_binding_sha256:'f'.repeat(64)}),f.env,100)).status,503);
    assert.equal((await handleOwnerRunpodStage(await makeRequest(f,{issued_at:1}),f.env,100)).status,403);
    f.sqlite.exec('UPDATE training_plans SET cancel_requested_at=99');
    assert.equal((await handleOwnerRunpodStage(await makeRequest(f),f.env,100)).status,403);
    assert.equal(f.writes(),0);
  } finally {f.sqlite.close();}
});
