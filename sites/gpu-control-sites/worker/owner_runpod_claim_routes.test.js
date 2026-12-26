import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { registerOwnerRunpodExecution } from './owner_runpod_execution_claim.js';
import { storeOwnerRunpodClaimCredential } from './owner_runpod_claim_credentials.js';
import { handleOwnerRunpodClaim } from './owner_runpod_claim_routes.js';

function fixture() {
  const sqlite=new DatabaseSync(':memory:');
  sqlite.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,
    dispatch_claimed_at INTEGER,dispatch_rejection TEXT,cancelled_at INTEGER,cancel_requested_at INTEGER,
    provider_result_json TEXT,cleanup_confirmed_at INTEGER);
    CREATE TABLE training_authorizations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,authorized_by TEXT,
      consumed_at INTEGER,authorized_at INTEGER,expires_at INTEGER);`);
  for(const path of ['0067_owner_runpod_execution_claims.sql','0068_owner_runpod_claim_credentials.sql'])
    sqlite.exec(readFileSync(new URL(`../drizzle/${path}`,import.meta.url),'utf8'));
  const identity={owner:'owner',runId:'a'.repeat(32),planFingerprint:'b'.repeat(64),
    workerFingerprint:'c'.repeat(64),ownerBindingSha256:'d'.repeat(64),now:100};
  sqlite.prepare('INSERT INTO training_plans VALUES(?,?,?,?,10,NULL,NULL,NULL,NULL,NULL)').run(identity.runId,identity.owner,
    identity.planFingerprint,JSON.stringify({provider:'runpod_gpu',execution_kind:'owner_selected_python',runtime_seconds:120}));
  sqlite.prepare('INSERT INTO training_authorizations VALUES(?,?,?,?,10,9,20)').run(identity.runId,identity.owner,
    identity.planFingerprint,identity.owner);
  const db={prepare(sql){return {bind(...args){return {async first(){return sqlite.prepare(sql).get(...args)||null;}};}};}};
  return {sqlite,db,identity};
}

async function signed(identity,key) {
  const body={run_id:identity.runId,worker_fingerprint:identity.workerFingerprint,
    owner_binding_sha256:identity.ownerBindingSha256,issued_at:100};
  const message=['gpu-control/runpod-owner-claim/v1',body.run_id,body.worker_fingerprint,
    body.owner_binding_sha256,String(body.issued_at)].join('\n');
  const signing=await crypto.subtle.importKey('raw',key,{name:'HMAC',hash:'SHA-256'},false,['sign']);
  body.signature=Buffer.from(await crypto.subtle.sign('HMAC',signing,new TextEncoder().encode(message))).toString('hex');
  return body;
}
function request(body) {return new Request('https://example.test/internal/runpod/owner-claim',{
  method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)});}

test('encrypted owner-bound key authenticates a single callback without exposing secrets',async()=>{
  const f=fixture(),key=new Uint8Array(32).fill(7),stateKey=Buffer.alloc(32,8).toString('base64');
  try {
    assert.equal(await registerOwnerRunpodExecution(f.db,f.identity),true);
    assert.equal(await storeOwnerRunpodClaimCredential(f.db,{...f.identity,keyId:'e'.repeat(32),keyBytes:key,
      stateKey,expiresAt:200}),true);
    const stored=f.sqlite.prepare('SELECT * FROM owner_runpod_claim_credentials').get();
    assert.equal(JSON.stringify(stored).includes(Buffer.from(key).toString('base64')),false);
    const env={DB:f.db,RUNPOD_STATE_KEY_B64:stateKey,OWNER_RUNPOD_CLAIM_ENDPOINT_ENABLED:'true'};
    const body=await signed(f.identity,key);
    const disabled=await handleOwnerRunpodClaim(request(body),{...env,OWNER_RUNPOD_CLAIM_ENDPOINT_ENABLED:'false'},100);
    assert.equal(disabled.status,404);
    const wrong=await handleOwnerRunpodClaim(request({...body,signature:'0'.repeat(64)}),env,100);
    assert.equal(wrong.status,403);
    const first=await handleOwnerRunpodClaim(request(body),env,100);
    assert.equal(first.status,200); assert.deepEqual(await first.json(),{accepted:true});
    const replay=await handleOwnerRunpodClaim(request(body),env,100);
    assert.equal(replay.status,403); assert.deepEqual(await replay.json(),{accepted:false});
  } finally { f.sqlite.close(); }
});

test('the per-run callback credential cannot outlive preparation plus the approved runtime',async()=>{
  const f=fixture(),key=new Uint8Array(32).fill(7),stateKey=Buffer.alloc(32,8).toString('base64');
  try {
    assert.equal(await registerOwnerRunpodExecution(f.db,f.identity),true);
    const value={...f.identity,keyId:'e'.repeat(32),keyBytes:key,stateKey};
    assert.equal(await storeOwnerRunpodClaimCredential(f.db,{...value,expiresAt:1991}),false);
    assert.equal(await storeOwnerRunpodClaimCredential(f.db,{...value,expiresAt:1990}),true);
  } finally {f.sqlite.close();}
});

test('cancelled or mismatched bindings cannot create callback credentials',async()=>{
  const f=fixture();
  try {
    await registerOwnerRunpodExecution(f.db,f.identity);
    const value={...f.identity,keyId:'e'.repeat(32),keyBytes:new Uint8Array(32),
      stateKey:Buffer.alloc(32,8).toString('base64'),expiresAt:200};
    assert.equal(await storeOwnerRunpodClaimCredential(f.db,{...value,workerFingerprint:'f'.repeat(64)}),false);
    f.sqlite.exec('UPDATE training_plans SET cancel_requested_at=99');
    assert.equal(await storeOwnerRunpodClaimCredential(f.db,value),false);
  } finally { f.sqlite.close(); }
});
