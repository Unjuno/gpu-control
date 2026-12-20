import assert from 'node:assert/strict';
import test from 'node:test';
import { createOwnerRunpodSender,createOwnerRunpodStatusReader } from '../worker/owner_runpod_transport.js';

const env={OWNER_RUNPOD_ENDPOINT_ID:'owner_123',OWNER_RUNPOD_WORKER_IMAGE:'ghcr.io/unjuno/worker@sha256:'+'a'.repeat(64),
  RUNPOD_OWNER_API_KEY:'test-runpod-secret-with-enough-length'};
const body={input:{plan:{runtime_seconds:120,image_digest:'sha256:'+'a'.repeat(64)},callback_key_b64:'secret'}};

test('owner sender targets only its pinned endpoint with bounded execution policy',async()=>{
  let request;
  const send=createOwnerRunpodSender(env,{fetchImpl:async(url,options)=>{request={url,options};
    return new Response(JSON.stringify({id:'job_1234',status:'IN_QUEUE'}));}});
  assert.equal((await send('owner_123',body)).id,'job_1234');
  assert.equal(request.url,'https://api.runpod.ai/v2/owner_123/run');
  assert.equal(request.options.redirect,'manual');
  assert.deepEqual(JSON.parse(request.options.body).policy,{executionTimeout:120000,ttl:540000});
  await assert.rejects(send('other_123',body),/TRANSPORT_INVALID/);
  await assert.rejects(send('owner_123',{input:{...body.input,plan:{...body.input.plan,image_digest:'sha256:'+'b'.repeat(64)}}}),/TRANSPORT_INVALID/);
});

test('redirects, errors and invalid responses are ambiguous and are never retried',async()=>{
  for (const response of [new Response(null,{status:302,headers:{location:'https://example.com'}}),
    new Response('untrusted error',{status:500}),new Response('not json')]) {
    let calls=0;
    const send=createOwnerRunpodSender(env,{fetchImpl:async()=>{calls++;return response;}});
    await assert.rejects(send('owner_123',body),/^Error: RUNPOD_OWNER_SEND_UNCERTAIN$/);
    assert.equal(calls,1);
  }
});

test('status reader uses the pinned endpoint and never treats missing jobs as cleanup',async()=>{
  let url;
  const read=createOwnerRunpodStatusReader(env,{fetchImpl:async(value)=>{url=value;
    return new Response(JSON.stringify({id:'job_1234',status:'IN_PROGRESS'}));}});
  assert.equal((await read('owner_123','job_1234')).status,'IN_PROGRESS');
  assert.equal(url,'https://api.runpod.ai/v2/owner_123/status/job_1234');
  await assert.rejects(read('other_123','job_1234'),/TRANSPORT_INVALID/);
  const missing=createOwnerRunpodStatusReader(env,{fetchImpl:async()=>new Response(null,{status:404})});
  await assert.rejects(missing('owner_123','job_1234'),/STATUS_UNCERTAIN/);
});
