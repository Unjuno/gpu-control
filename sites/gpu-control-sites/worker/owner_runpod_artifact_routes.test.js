import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { registerOwnerRunpodExecution,claimOwnerRunpodExecution } from './owner_runpod_execution_claim.js';
import { storeOwnerRunpodClaimCredential } from './owner_runpod_claim_credentials.js';
import { handleOwnerRunpodArtifact } from './owner_runpod_artifact_routes.js';
import { sha256Hex } from './sha256.js';
import { readOwnerRunpodArtifact,readOwnerRunpodCheckpoint } from './owner_runpod_artifact_read.js';

async function fixture() {
  const sqlite=new DatabaseSync(':memory:');
  sqlite.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,
    dispatch_claimed_at INTEGER,dispatch_rejection TEXT,cancelled_at INTEGER,cancel_requested_at INTEGER,
    provider_result_json TEXT,cleanup_confirmed_at INTEGER);
    CREATE TABLE training_authorizations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,authorized_by TEXT,
      consumed_at INTEGER,authorized_at INTEGER,expires_at INTEGER);`);
  for(const file of ['0067_owner_runpod_execution_claims.sql','0068_owner_runpod_claim_credentials.sql','0069_owner_runpod_artifacts.sql'])
    sqlite.exec(readFileSync(new URL(`../drizzle/${file}`,import.meta.url),'utf8'));
  const identity={owner:'owner',runId:'a'.repeat(32),planFingerprint:'b'.repeat(64),
    workerFingerprint:'c'.repeat(64),ownerBindingSha256:'d'.repeat(64),now:100};
  sqlite.prepare('INSERT INTO training_plans VALUES(?,?,?,?,10,NULL,NULL,NULL,NULL,NULL)').run(identity.runId,identity.owner,
    identity.planFingerprint,JSON.stringify({provider:'runpod_gpu',execution_kind:'owner_selected_python',runtime_seconds:120,
      manifest:{outputs:['metrics.json','checkpoint/model.pt','checkpoints']}}));
  sqlite.prepare('INSERT INTO training_authorizations VALUES(?,?,?,?,10,9,20)').run(identity.runId,identity.owner,
    identity.planFingerprint,identity.owner);
  const db={prepare(sql){return {bind(...args){return {async first(){return sqlite.prepare(sql).get(...args)||null;},
    async all(){return {results:sqlite.prepare(sql).all(...args)};}};}};}};
  const key=new Uint8Array(32).fill(7),stateKey=Buffer.alloc(32,8).toString('base64');
  assert.equal(await registerOwnerRunpodExecution(db,identity),true);
  assert.equal(await storeOwnerRunpodClaimCredential(db,{...identity,keyId:'e'.repeat(32),keyBytes:key,stateKey,expiresAt:200}),true);
  assert.equal(await claimOwnerRunpodExecution(db,identity),true);
  const objects=new Map();
  const bucket={async put(path,stream,options){
    const bytes=new Uint8Array(await new Response(stream).arrayBuffer());
    if (await sha256Hex(bytes)!==Buffer.from(options.sha256).toString('hex')) throw Error('checksum');
    if (objects.has(path)) return null;
    objects.set(path,{bytes,metadata:options.customMetadata}); return {size:bytes.length};
  },async get(path,{range}) {
    const object=objects.get(path); if (!object) return null;
    const slice=object.bytes.slice(range.offset,range.offset+range.length);
    return {size:object.bytes.length,range,customMetadata:object.metadata,arrayBuffer:async()=>slice.buffer};
  }};
  return {sqlite,identity,key,objects,env:{DB:db,BUCKET:bucket,RUNPOD_STATE_KEY_B64:stateKey,
    OWNER_RUNPOD_CLAIM_ENDPOINT_ENABLED:'true'}};
}
async function request(f,bytes,path='checkpoint/model.pt',bodyOverride={}) {
  const b={run_id:f.identity.runId,worker_fingerprint:f.identity.workerFingerprint,
    owner_binding_sha256:f.identity.ownerBindingSha256,path,size_bytes:bytes.length,sha256:await sha256Hex(bytes),issued_at:100,
    ...bodyOverride};
  const message=['gpu-control/runpod-owner-artifact/v1',b.run_id,b.worker_fingerprint,b.owner_binding_sha256,
    b.path,String(b.size_bytes),b.sha256,String(b.issued_at)].join('\n');
  const key=await crypto.subtle.importKey('raw',f.key,{name:'HMAC',hash:'SHA-256'},false,['sign']);
  b.signature=Buffer.from(await crypto.subtle.sign('HMAC',key,new TextEncoder().encode(message))).toString('hex');
  return new Request('https://example.test/internal/runpod/owner-artifact',{method:'POST',
    headers:{'content-type':'application/octet-stream','content-length':String(bytes.length),
      'x-gpu-control-artifact':Buffer.from(JSON.stringify(b)).toString('base64url')},body:bytes});
}

test('declared signed output is streamed, checksum verified, and durably bound once',async()=>{
  const f=await fixture();
  try {
    const bytes=new TextEncoder().encode('checkpoint data');
    const first=await handleOwnerRunpodArtifact(await request(f,bytes),f.env,100);
    assert.equal(first.status,200);
    const receipt=await first.json();
    assert.equal(receipt.sha256,await sha256Hex(bytes)); assert.equal(receipt.durable,true);
    assert.equal(receipt.artifact_id,await sha256Hex('checkpoint/model.pt'));
    assert.equal(f.sqlite.prepare('SELECT state FROM owner_runpod_artifacts').get().state,'ready');
    assert.equal(f.objects.size,1);
    const read=await readOwnerRunpodArtifact(f.env,'owner',{run_id:f.identity.runId,
      artifact_id:receipt.artifact_id,offset:0,max_bytes:4});
    assert.equal(Buffer.from(read.machine_state.data,'base64').toString(),'chec');
    assert.equal(read.machine_state.sha256,receipt.sha256);
    assert.equal(read.machine_state.integrity,'unverified_until_full_file_sha256_matches');
    const checkpoint=await readOwnerRunpodCheckpoint(f.env,'owner',{run_id:f.identity.runId,offset:0,max_bytes:4});
    assert.equal(checkpoint.machine_state.artifact_id,receipt.artifact_id);
    assert.deepEqual(checkpoint.next_allowed_actions,['training_checkpoint']);
    await assert.rejects(readOwnerRunpodArtifact(f.env,'other',{run_id:f.identity.runId,
      artifact_id:receipt.artifact_id,offset:0,max_bytes:4}),/RESULT_NOT_READY/);
    assert.equal((await handleOwnerRunpodArtifact(await request(f,bytes),f.env,100)).status,403);
  } finally {f.sqlite.close();}
});

test('undeclared or mismatched owner output never reaches storage',async()=>{
  const f=await fixture();
  try {
    const bytes=new TextEncoder().encode('x');
    assert.equal((await handleOwnerRunpodArtifact(await request(f,bytes,'artifacts/unapproved.txt'),f.env,100)).status,403);
    assert.equal((await handleOwnerRunpodArtifact(await request(f,bytes,'metrics.json',
      {owner_binding_sha256:'f'.repeat(64)}),f.env,100)).status,403);
    assert.equal(f.objects.size,0);
  } finally {f.sqlite.close();}
});

test('a file under a declared checkpoint directory is accepted',async()=>{
  const f=await fixture();
  try {
    const bytes=new TextEncoder().encode('checkpoint');
    const response=await handleOwnerRunpodArtifact(await request(f,bytes,'checkpoints/epoch.pt'),f.env,100);
    assert.equal(response.status,200);
    assert.equal(f.sqlite.prepare('SELECT path FROM owner_runpod_artifacts').get().path,'checkpoints/epoch.pt');
  } finally {f.sqlite.close();}
});

test('checksum failure leaves a fenced uncertain upload rather than a durable receipt',async()=>{
  const f=await fixture();
  try {
    const bytes=new TextEncoder().encode('x');
    const signedRequest=await request(f,bytes,'metrics.json',{sha256:'f'.repeat(64)});
    const envelope=JSON.parse(Buffer.from(signedRequest.headers.get('x-gpu-control-artifact'),'base64url').toString());
    assert.equal(envelope.signature,'f5827a7a3e87a8b0b78a0bc07f58b99d5711e7ea302335ef45730020cfc0df48');
    const result=await handleOwnerRunpodArtifact(signedRequest,f.env,100);
    assert.equal(result.status,503);
    assert.equal(f.sqlite.prepare('SELECT state FROM owner_runpod_artifacts').get().state,'uploading');
    assert.equal(f.objects.size,0);
  } finally {f.sqlite.close();}
});
