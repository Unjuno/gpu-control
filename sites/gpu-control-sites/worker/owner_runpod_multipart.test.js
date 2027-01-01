import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';
import { beginOwnerRunpodMultipart,putOwnerRunpodMultipartPart,completeOwnerRunpodMultipart,RUNPOD_PART_BYTES }
  from './owner_runpod_multipart.js';
import { handleOwnerRunpodMultipart } from './owner_runpod_multipart_routes.js';
import { handleOwnerRunpodInput } from './owner_runpod_input_routes.js';
import { cleanupOwnerRunpodInputs } from './owner_runpod_input_cleanup.js';
import { stageOwnerRunpodInput } from './owner_runpod_input_stage.js';
import { RUNPOD_MAX_ARCHIVE } from './owner_runpod_input_limits.js';
import { storeOwnerRunpodClaimCredential } from './owner_runpod_claim_credentials.js';

async function fixture(extended=false) {
  const raw=new DatabaseSync(':memory:');
  raw.exec(`CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,
    cancelled_at INTEGER,cancel_requested_at INTEGER,dispatch_rejection TEXT,provider_result_json TEXT,cleanup_confirmed_at INTEGER,
    dispatch_claimed_at INTEGER);
    CREATE TABLE owner_runpod_execution_claims(plan_id TEXT PRIMARY KEY,owner_id TEXT,plan_fingerprint TEXT,worker_fingerprint TEXT,
      owner_binding_sha256 TEXT,claimed_at INTEGER);`);
  for(const file of ['0068_owner_runpod_claim_credentials.sql','0070_owner_runpod_inputs.sql','0077_owner_runpod_multipart.sql',
    '0084_owner_runpod_large_inputs.sql'])
    raw.exec(readFileSync(new URL(`../drizzle/${file}`,import.meta.url),'utf8'));
  const owner='owner',runId='a'.repeat(32),ownerBindingSha256='c'.repeat(64),now=100;
  const bytes=new Uint8Array(RUNPOD_PART_BYTES+17).fill(42),sha256=await sha256Hex(bytes);
  const workerPlan={run_id:runId,owner_binding_sha256:ownerBindingSha256,source_sha256:sha256};
  const workerFingerprint=await sha256Hex(canonicalJson(workerPlan));
  const digest='sha256:'+'d'.repeat(64);
  const json=JSON.stringify({provider:'runpod_gpu',execution_kind:'owner_selected_python',runtime_seconds:120,
    ...(extended ? {image_digest:digest,release_bound:true,provider_charge_hard_capped:true,
      funding:{large_input_worker_digest:digest,wheelhouse_limit_bytes:4*1024**3}} : {})});
  const planFingerprint=await sha256Hex(JSON.stringify([owner,json]));
  raw.prepare('INSERT INTO training_plans VALUES(?,?,?,?,NULL,NULL,NULL,NULL,NULL,?)').run(runId,owner,planFingerprint,json,90);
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

test('an old plan cannot create a second receipt set after the D1 migration',async()=>{
  const f=await fixture();try {
    await assert.rejects(beginOwnerRunpodMultipart(f.env,{...f.args,largeInputs:true}),/PROFILE_MISMATCH/);
    await assert.rejects(beginOwnerRunpodMultipart(f.env,{...f.args,kind:'wheelhouse',sizeBytes:2*1024**3+1024**2+1}),/INVALID/);
    assert.equal(f.creates(),0);
    assert.equal((await beginOwnerRunpodMultipart(f.env,f.args)).state,'uploading');
    await assert.rejects(beginOwnerRunpodMultipart(f.env,{...f.args,largeInputs:true}),/PROFILE_MISMATCH/);
    assert.equal(f.creates(),1);
  } finally {f.raw.close();}
});

// Exercise the full ledger, authenticated reader and cleanup at the largest
// legal offset without allocating four GiB on every CI run.
test('a 513-part wheel archive remains owner-bound and recoverable after upload',async()=>{
  const f=await fixture(true);
  const {env,raw,args:a}=f, objects=new Map(),deleted=[];
  try {
    const key=new Uint8Array(32).fill(7),stateKey=Buffer.alloc(32,8).toString('base64');
    assert.equal(await storeOwnerRunpodClaimCredential(env.DB,{...a,keyId:'f'.repeat(32),keyBytes:key,
      stateKey,expiresAt:200}),true);
    env.RUNPOD_STATE_KEY_B64=stateKey;env.OWNER_RUNPOD_CLAIM_ENDPOINT_ENABLED='true';
    const size=RUNPOD_MAX_ARCHIVE, count=Math.ceil(size/RUNPOD_PART_BYTES);
    assert.equal(count,513);
    const args={...a,largeInputs:true,kind:'wheelhouse',sha256:'7'.repeat(64),sizeBytes:size};
    const put=(path,length,customMetadata)=>{
      const obj={size:length,customMetadata};objects.set(path,obj);return obj;
    };
    let creates=0,completes=0,metadata;
    env.BUCKET={async put(path,body,options){return put(path,body.length,options.customMetadata);},
      async createMultipartUpload(_path,options){creates++;metadata=options.customMetadata;return {uploadId:'one'};},
      resumeMultipartUpload(path,id){assert.equal(id,'one');return {
        async uploadPart(number,bytes){assert.ok(bytes.length<=RUNPOD_PART_BYTES);return {partNumber:number,etag:'e'+number};},
        async complete(parts){completes++;assert.equal(parts.length,count);
          assert.ok(parts.every((p,i)=>p.partNumber===i+1 && p.etag==='e'+(i+1)));
          return put(path,size,metadata);}};},
      async get(path){return {...objects.get(path),body:new Uint8Array([0])};},
      async head(path){return objects.get(path)||null;},
      async delete(path){deleted.push(path);objects.delete(path);}};
    await assert.rejects(beginOwnerRunpodMultipart(env,{...args,sizeBytes:size+1}),/INVALID/);
    await assert.rejects(beginOwnerRunpodMultipart(env,{...a,largeInputs:true,sizeBytes:68*1024**2+1}),/INVALID/);
    await assert.rejects(beginOwnerRunpodMultipart(env,a),/PROFILE_MISMATCH/);
    assert.equal(creates,0);
    assert.equal((await stageOwnerRunpodInput(env,{...a,largeInputs:true,body:f.bytes})).state,'ready');
    assert.deepEqual(await beginOwnerRunpodMultipart(env,args),{state:'uploading',part_count:count});
    assert.equal((await beginOwnerRunpodMultipart(env,args)).state,'uncertain');
    const seed=raw.prepare("INSERT INTO owner_runpod_multipart_parts_v2 VALUES(?,'wheelhouse',?,?,?,?,'ready')");
    for(let i=1;i<count;i++) seed.run(a.runId,i,'8'.repeat(64),RUNPOD_PART_BYTES,'e'+i);
    assert.equal((await completeOwnerRunpodMultipart(env,args)).state,'uncertain');
    const last=new Uint8Array(size-(count-1)*RUNPOD_PART_BYTES);
    const part={...args,partNumber:count,partSha256:await sha256Hex(last),bytes:last};
    assert.equal((await putOwnerRunpodMultipartPart(env,{...part,sizeBytes:size-1})).state,'uncertain');
    assert.equal((await putOwnerRunpodMultipartPart(env,part)).state,'ready');
    assert.equal((await putOwnerRunpodMultipartPart(env,part)).state,'uncertain');
    assert.equal((await completeOwnerRunpodMultipart(env,args)).size_bytes,size);
    assert.equal((await completeOwnerRunpodMultipart(env,args)).state,'uncertain');
    assert.equal(creates,1);assert.equal(completes,1);
    const sign=await crypto.subtle.importKey('raw',key,{name:'HMAC',hash:'SHA-256'},false,['sign']);
    const message=['gpu-control/runpod-owner-input/v1',a.runId,a.workerFingerprint,a.ownerBindingSha256,'wheelhouse','100'].join('\n');
    const signature=Buffer.from(await crypto.subtle.sign('HMAC',sign,new TextEncoder().encode(message))).toString('hex');
    const request=()=>new Request('https://example.test/internal/runpod/owner-input',{method:'POST',
      headers:{'content-type':'application/json'},body:JSON.stringify({run_id:a.runId,worker_fingerprint:a.workerFingerprint,
        owner_binding_sha256:a.ownerBindingSha256,kind:'wheelhouse',issued_at:100,signature})});
    assert.equal((await handleOwnerRunpodInput(request(),env,100)).status,403);
    raw.exec('UPDATE owner_runpod_execution_claims SET claimed_at=100');
    const response=await handleOwnerRunpodInput(request(),env,100);
    assert.equal(response.status,200);
    assert.equal(response.headers.get('content-length'),String(size));
    assert.equal(response.headers.get('x-gpu-control-sha256'),args.sha256);
    raw.exec(`CREATE TABLE owner_runpod_upload_stages(plan_id TEXT,owner_id TEXT,fingerprint TEXT,state TEXT,
      sandbox_id TEXT,worker_fingerprint TEXT)`);
    raw.prepare('INSERT INTO owner_runpod_upload_stages VALUES(?,?,?,?,?,?)')
      .run(a.runId,a.owner,a.planFingerprint,'uploaded','sb-12345678',a.workerFingerprint);
    assert.equal((await cleanupOwnerRunpodInputs(env,a)).state,'pending');
    raw.exec(`CREATE TABLE owner_runpod_artifacts(plan_id TEXT); ALTER TABLE training_plans ADD COLUMN provider_observation_json TEXT;
      UPDATE training_plans SET provider_result_json='{"state":"completed_gpu_unverified"}'`);
    a.now=110;
    a.releaseObservation=JSON.stringify({state:'cleanup_pending',provider_terminal_state:'completed',
      empty_since:100,compute_released_at:108,runpod_release_binding:'5'.repeat(64),runpod_terminal_binding:'6'.repeat(64)});
    raw.prepare('UPDATE training_plans SET provider_observation_json=?').run(a.releaseObservation);
    assert.equal((await handleOwnerRunpodInput(request(),env,100)).status,403);
    assert.equal((await cleanupOwnerRunpodInputs(env,{...a,owner:'other'})).state,'pending');
    assert.equal(deleted.length,0);
    assert.equal((await cleanupOwnerRunpodInputs(env,a)).state,'confirmed');
    assert.equal((await cleanupOwnerRunpodInputs(env,a)).state,'confirmed');
    assert.equal(deleted.length,2);assert.equal(objects.size,0);
    assert.equal(raw.prepare('SELECT COUNT(*) AS n FROM owner_runpod_inputs').get().n,0);
    assert.deepEqual(raw.prepare('PRAGMA foreign_key_check').all(),[]);
  } finally {raw.close();}
});
