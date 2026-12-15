import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';
import { beginOwnerRunpodMultipart,putOwnerRunpodMultipartPart,completeOwnerRunpodMultipart,RUNPOD_PART_BYTES }
  from './owner_runpod_multipart.js';
import { handleOwnerRunpodMultipart } from './owner_runpod_multipart_routes.js';
import { storeOwnerRunpodClaimCredential } from './owner_runpod_claim_credentials.js';

async function fixture() {
  const raw=new DatabaseSync(':memory:');
  raw.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,
    cancelled_at INTEGER,cancel_requested_at INTEGER,dispatch_rejection TEXT,provider_result_json TEXT,cleanup_confirmed_at INTEGER,
    dispatch_claimed_at INTEGER);
    CREATE TABLE owner_runpod_execution_claims(plan_id TEXT PRIMARY KEY,owner_id TEXT,plan_fingerprint TEXT,worker_fingerprint TEXT,
      owner_binding_sha256 TEXT,claimed_at INTEGER);`);
  for(const file of ['0068_owner_runpod_claim_credentials.sql','0070_owner_runpod_inputs.sql','0077_owner_runpod_multipart.sql'])
    raw.exec(readFileSync(new URL(`../drizzle/${file}`,import.meta.url),'utf8'));
  const owner='owner',runId='a'.repeat(32),planFingerprint='b'.repeat(64),ownerBindingSha256='c'.repeat(64),now=100;
  const bytes=new Uint8Array(RUNPOD_PART_BYTES+17).fill(42),sha256=await sha256Hex(bytes);
  const workerPlan={run_id:runId,owner_binding_sha256:ownerBindingSha256,source_sha256:sha256};
  const workerFingerprint=await sha256Hex(canonicalJson(workerPlan));
  raw.prepare('INSERT INTO training_plans VALUES(?,?,?,?,NULL,NULL,NULL,NULL,NULL,?)').run(runId,owner,planFingerprint,
    JSON.stringify({provider:'runpod_gpu',execution_kind:'owner_selected_python',runtime_seconds:120}),90);
  raw.prepare('INSERT INTO owner_runpod_execution_claims VALUES(?,?,?,?,?,NULL)').run(runId,owner,planFingerprint,workerFingerprint,ownerBindingSha256);
  const DB={prepare(sql){return {bind(...args){return {async first(){return raw.prepare(sql).get(...args)||null;},
    async all(){return {results:raw.prepare(sql).all(...args)};},async run(){const r=raw.prepare(sql).run(...args);return {meta:{changes:Number(r.changes)}};}};}};}};
  let creates=0,completes=0;const uploaded=new Map();let metadata;
  const BUCKET={async createMultipartUpload(_key,options){creates++;metadata=options.customMetadata;return {uploadId:'upload-1'};},
    resumeMultipartUpload(_key,id){assert.equal(id,'upload-1');return {
      async uploadPart(number,part){uploaded.set(number,part.slice());return {partNumber:number,etag:`etag-${number}`};},
      async complete(parts){completes++;assert.deepEqual(parts.map(x=>x.partNumber),[1,2]);
        return {size:[...uploaded.values()].reduce((n,p)=>n+p.length,0),customMetadata:metadata};}};}};
  return {raw,env:{DB,BUCKET},bytes,uploaded,creates:()=>creates,completes:()=>completes,
    args:{owner,runId,planFingerprint,workerPlan,workerFingerprint,ownerBindingSha256,kind:'source',sha256,sizeBytes:bytes.length,now}};
}
test('streams a bound source through ordered parts exactly once and publishes a ready input',async()=>{
  const f=await fixture();try {
    assert.deepEqual(await beginOwnerRunpodMultipart(f.env,f.args),{state:'uploading',part_count:2});
    assert.deepEqual(await beginOwnerRunpodMultipart(f.env,f.args),{state:'uncertain'});
    for(let index=0;index<2;index++) {
      const bytes=f.bytes.slice(index*RUNPOD_PART_BYTES,(index+1)*RUNPOD_PART_BYTES);
      const input={...f.args,partNumber:index+1,partSha256:await sha256Hex(bytes),bytes};
      assert.deepEqual(await putOwnerRunpodMultipartPart(f.env,input),{state:'ready',part_number:index+1});
      assert.deepEqual(await putOwnerRunpodMultipartPart(f.env,input),{state:'uncertain'});
    }
    assert.deepEqual(await completeOwnerRunpodMultipart(f.env,f.args),{state:'ready',kind:'source',sha256:f.args.sha256,size_bytes:f.bytes.length});
    assert.deepEqual(await completeOwnerRunpodMultipart(f.env,f.args),{state:'uncertain'});
    assert.equal(f.creates(),1);assert.equal(f.completes(),1);
    assert.equal(f.raw.prepare('SELECT state FROM owner_runpod_inputs').get().state,'ready');
  } finally {f.raw.close();}
});

test('authenticated multipart route binds actions and part bytes to the owner worker',async()=>{
  const f=await fixture();try {
    const key=new Uint8Array(32).fill(7),stateKey=Buffer.alloc(32,8).toString('base64');
    assert.equal(await storeOwnerRunpodClaimCredential(f.env.DB,{...f.args,keyId:'f'.repeat(32),keyBytes:key,
      stateKey,expiresAt:200}),true);
    f.env.RUNPOD_STATE_KEY_B64=stateKey;f.env.OWNER_RUNPOD_STAGE_ENABLED='true';
    const signed=await crypto.subtle.importKey('raw',key,{name:'HMAC',hash:'SHA-256'},false,['sign']);
    async function request(action,number=0,part=new Uint8Array()) {
      const a=f.args,partHash=part.length?await sha256Hex(part):'';
      const body={action,run_id:a.runId,worker_fingerprint:a.workerFingerprint,owner_binding_sha256:a.ownerBindingSha256,
        worker_plan:a.workerPlan,kind:a.kind,size_bytes:a.sizeBytes,sha256:a.sha256,part_number:number,
        part_size:part.length,part_sha256:partHash,issued_at:a.now};
      const message=['gpu-control/runpod-owner-multipart/v1',action,a.runId,a.workerFingerprint,a.ownerBindingSha256,
        a.kind,String(a.sizeBytes),a.sha256,String(number),String(part.length),partHash,String(a.now)].join('\n');
      body.signature=Buffer.from(await crypto.subtle.sign('HMAC',signed,new TextEncoder().encode(message))).toString('hex');
      return new Request('https://example.test/internal/runpod/owner-stage-multipart',{method:'POST',headers:{
        'content-type':'application/octet-stream','content-length':String(part.length),
        'x-gpu-control-stage':Buffer.from(JSON.stringify(body)).toString('base64url')},body:part});
    }
    const wrong=await request('begin');wrong.headers.set('x-gpu-control-stage','bad');
    assert.equal((await handleOwnerRunpodMultipart(wrong,f.env,100)).status,503);
    assert.deepEqual(await (await handleOwnerRunpodMultipart(await request('begin'),f.env,100)).json(),
      {accepted:true,state:'uploading',part_count:2});
    for(let index=0;index<2;index++) {
      const part=f.bytes.slice(index*RUNPOD_PART_BYTES,(index+1)*RUNPOD_PART_BYTES);
      assert.deepEqual(await (await handleOwnerRunpodMultipart(await request('part',index+1,part),f.env,100)).json(),
        {accepted:true,state:'ready',part_number:index+1});
    }
    assert.deepEqual(await (await handleOwnerRunpodMultipart(await request('complete'),f.env,100)).json(),
      {accepted:true,state:'ready',kind:'source',sha256:f.args.sha256,size_bytes:f.bytes.length});
  } finally {f.raw.close();}
});
test('mismatched bytes, missing parts, cancellation, and another owner cannot complete',async()=>{
  const f=await fixture();try {
    assert.deepEqual(await beginOwnerRunpodMultipart(f.env,{...f.args,owner:'other'}),{state:'uncertain'});
    assert.deepEqual(await beginOwnerRunpodMultipart(f.env,f.args),{state:'uploading',part_count:2});
    const bytes=f.bytes.slice(0,RUNPOD_PART_BYTES);
    await assert.rejects(putOwnerRunpodMultipartPart(f.env,{...f.args,partNumber:1,partSha256:'0'.repeat(64),bytes}),/INVALID/);
    assert.deepEqual(await completeOwnerRunpodMultipart(f.env,f.args),{state:'uncertain'});
    f.raw.exec('UPDATE training_plans SET cancel_requested_at=101');
    assert.deepEqual(await putOwnerRunpodMultipartPart(f.env,{...f.args,partNumber:1,partSha256:await sha256Hex(bytes),bytes}),{state:'uncertain'});
    assert.equal(f.completes(),0);
  } finally {f.raw.close();}
});

test('lost part response stays fenced and cannot overwrite the provider part',async()=>{
  const f=await fixture();try {
    assert.equal((await beginOwnerRunpodMultipart(f.env,f.args)).state,'uploading');
    let calls=0;f.env.BUCKET.resumeMultipartUpload=()=>({async uploadPart(){calls++;throw new Error('response lost');}});
    const bytes=f.bytes.slice(0,RUNPOD_PART_BYTES);
    const input={...f.args,partNumber:1,partSha256:await sha256Hex(bytes),bytes};
    await assert.rejects(putOwnerRunpodMultipartPart(f.env,input),/response lost/);
    assert.deepEqual(await putOwnerRunpodMultipartPart(f.env,input),{state:'uncertain'});
    assert.equal(f.raw.prepare('SELECT state FROM owner_runpod_multipart_parts').get().state,'uploading');
    assert.equal(calls,1);
  } finally {f.raw.close();}
});
