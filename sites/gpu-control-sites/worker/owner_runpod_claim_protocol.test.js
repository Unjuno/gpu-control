import assert from 'node:assert/strict';
import test from 'node:test';
import { authenticateOwnerRunpodClaim } from './owner_runpod_claim_protocol.js';

const run='a'.repeat(32), worker='b'.repeat(64), ownerBinding='c'.repeat(64), plan='d'.repeat(64);
async function signed(key,changes={}) {
  const body={run_id:run,worker_fingerprint:worker,owner_binding_sha256:ownerBinding,issued_at:100,...changes};
  const msg=['gpu-control/runpod-owner-claim/v1',body.run_id,body.worker_fingerprint,
    body.owner_binding_sha256,String(body.issued_at)].join('\n');
  const k=await crypto.subtle.importKey('raw',key,{name:'HMAC',hash:'SHA-256'},false,['sign']);
  body.signature=Buffer.from(await crypto.subtle.sign('HMAC',k,new TextEncoder().encode(msg))).toString('hex');
  return body;
}
function fixture() {
  let claims=0,used=false;
  const db={prepare(){return {bind(...args){return {async first(){
    claims++;
    assert.equal(args[1],run); assert.equal(args[2],'owner'); assert.equal(args[3],plan);
    assert.equal(args[4],worker); assert.equal(args[5],ownerBinding);
    if (used) return null; used=true; return {plan_id:run};
  }};}};}};
  const secret=new Uint8Array(32).fill(7);
  const load=async id=>id===run?{owner:'owner',planFingerprint:plan,key:secret.slice(),expiresAt:200}:null;
  return {db,secret,load,count:()=>claims};
}

test('only a valid worker claim reaches the durable one-shot fence',async()=>{
  const f=fixture(),body=await signed(f.secret);
  // Shared with the worker's Python implementation.
  assert.equal(body.signature,'6719af55cc6ec6539afdc74cbd616b9e5ecfc48cc76dfb2b6b8cc5067f552171');
  assert.deepEqual(await authenticateOwnerRunpodClaim(f.db,body,100,f.load),{accepted:true});
  assert.deepEqual(await authenticateOwnerRunpodClaim(f.db,body,100,f.load),{accepted:false});
  assert.equal(f.count(),2);
});

test('tampered, expired and malformed requests cannot reach the database',async()=>{
  const f=fixture(),body=await signed(f.secret);
  for(const [candidate,now] of [[{...body,signature:'0'.repeat(64)},100],
    [{...body,worker_fingerprint:'e'.repeat(64)},100],[body,161],
    [{...body,owner:'attacker'},100],[{...body,issued_at:true},100]]) {
    assert.deepEqual(await authenticateOwnerRunpodClaim(f.db,candidate,now,f.load),{accepted:false});
  }
  assert.equal(f.count(),0);
});
