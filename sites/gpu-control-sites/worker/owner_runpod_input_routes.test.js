import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { registerOwnerRunpodExecution,claimOwnerRunpodExecution } from './owner_runpod_execution_claim.js';
import { storeOwnerRunpodClaimCredential } from './owner_runpod_claim_credentials.js';
import { handleOwnerRunpodInput } from './owner_runpod_input_routes.js';
import { handleOwnerRunpodControl } from './owner_runpod_control_routes.js';

test('input read is scoped to an authenticated claimed worker and immutable object',async()=>{
  const sqlite=new DatabaseSync(':memory:');
  sqlite.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,
    dispatch_claimed_at INTEGER,dispatch_rejection TEXT,cancelled_at INTEGER,cancel_requested_at INTEGER,
    provider_result_json TEXT,cleanup_confirmed_at INTEGER);
    CREATE TABLE training_authorizations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,authorized_by TEXT,
      consumed_at INTEGER,authorized_at INTEGER,expires_at INTEGER);`);
  for(const file of ['0067_owner_runpod_execution_claims.sql','0068_owner_runpod_claim_credentials.sql','0070_owner_runpod_inputs.sql'])
    sqlite.exec(readFileSync(new URL(`../drizzle/${file}`,import.meta.url),'utf8'));
  const identity={owner:'owner',runId:'a'.repeat(32),planFingerprint:'b'.repeat(64),
    workerFingerprint:'c'.repeat(64),ownerBindingSha256:'d'.repeat(64),now:100};
  const digest='e'.repeat(64),key=new Uint8Array(32).fill(7),stateKey=Buffer.alloc(32,8).toString('base64');
  sqlite.prepare('INSERT INTO training_plans VALUES(?,?,?,?,10,NULL,NULL,NULL,NULL,NULL)').run(identity.runId,identity.owner,
    identity.planFingerprint,JSON.stringify({provider:'runpod_gpu',execution_kind:'owner_selected_python',runtime_seconds:120}));
  sqlite.prepare('INSERT INTO training_authorizations VALUES(?,?,?,?,10,9,20)').run(identity.runId,identity.owner,identity.planFingerprint,identity.owner);
  const db={prepare(sql){return {bind(...args){return {async first(){return sqlite.prepare(sql).get(...args)||null;}};}};}};
  try {
    assert.equal(await registerOwnerRunpodExecution(db,identity),true);
    assert.equal(await storeOwnerRunpodClaimCredential(db,{...identity,keyId:'f'.repeat(32),keyBytes:key,stateKey,expiresAt:200}),true);
    sqlite.prepare(`INSERT INTO owner_runpod_inputs VALUES(?,?,?,?,?,?,?,'ready',?)`).run(identity.runId,identity.owner,
      identity.planFingerprint,identity.workerFingerprint,'source',digest,3,100);
    const env={DB:db,RUNPOD_STATE_KEY_B64:stateKey,OWNER_RUNPOD_CLAIM_ENDPOINT_ENABLED:'true',BUCKET:{
      async get(){return {size:3,body:new TextEncoder().encode('abc'),customMetadata:{run_id:identity.runId,
        worker_fingerprint:identity.workerFingerprint,kind:'source',sha256:digest}};}}};
    const body={run_id:identity.runId,worker_fingerprint:identity.workerFingerprint,
      owner_binding_sha256:identity.ownerBindingSha256,kind:'source',issued_at:100};
    const message=['gpu-control/runpod-owner-input/v1',body.run_id,body.worker_fingerprint,
      body.owner_binding_sha256,body.kind,String(body.issued_at)].join('\n');
    const sign=await crypto.subtle.importKey('raw',key,{name:'HMAC',hash:'SHA-256'},false,['sign']);
    body.signature=Buffer.from(await crypto.subtle.sign('HMAC',sign,new TextEncoder().encode(message))).toString('hex');
    const request=(value)=>new Request('https://example.test/internal/runpod/owner-input',{
      method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(value)});
    assert.equal((await handleOwnerRunpodInput(request(body),env,100)).status,403);
    assert.equal(await claimOwnerRunpodExecution(db,identity),true);
    assert.equal((await handleOwnerRunpodInput(request({...body,signature:'0'.repeat(64)}),env,100)).status,403);
    assert.equal((await handleOwnerRunpodInput(request({...body,kind:'wheelhouse'}),env,100)).status,403);
    const response=await handleOwnerRunpodInput(request(body),env,100);
    assert.equal(response.status,200); assert.equal(await response.text(),'abc');
    assert.equal(response.headers.get('x-gpu-control-sha256'),digest);
    const control={run_id:body.run_id,worker_fingerprint:body.worker_fingerprint,
      owner_binding_sha256:body.owner_binding_sha256,issued_at:100};
    const controlMessage=['gpu-control/runpod-owner-control/v1',control.run_id,control.worker_fingerprint,
      control.owner_binding_sha256,String(control.issued_at)].join('\n');
    control.signature=Buffer.from(await crypto.subtle.sign('HMAC',sign,new TextEncoder().encode(controlMessage))).toString('hex');
    const controlRequest=(value)=>new Request('https://example.test/internal/runpod/owner-control',{
      method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(value)});
    assert.deepEqual(await (await handleOwnerRunpodControl(controlRequest(control),env,100)).json(),{stop:false});
    assert.equal((await handleOwnerRunpodControl(controlRequest({...control,signature:'0'.repeat(64)}),env,100)).status,403);
    sqlite.exec('UPDATE training_plans SET cancel_requested_at=100');
    assert.equal((await handleOwnerRunpodInput(request(body),env,100)).status,403);
    assert.deepEqual(await (await handleOwnerRunpodControl(controlRequest(control),env,100)).json(),{stop:true});
  } finally {sqlite.close();}
});
