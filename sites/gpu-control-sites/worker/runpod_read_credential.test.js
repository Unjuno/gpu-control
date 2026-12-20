import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readOwnerRunpodApiKey, readRunpodApiKey, readRunpodReadApiKey } from './runpod_configuration.js';
import { createOwnerRunpodSender } from './owner_runpod_transport.js';
import { createOwnerRunpodStatusReader, createOwnerRunpodCancelSender } from './owner_runpod_status_transport.js';

test('read-only credential is separate from job execution and fails closed when invalid', () => {
  const job = 'job-' + 'a'.repeat(32);
  const read = 'read-' + 'b'.repeat(32);
  assert.equal(readRunpodReadApiKey({RUNPOD_API_KEY:job}), '');
  assert.equal(readRunpodReadApiKey({RUNPOD_API_KEY:job,RUNPOD_READ_API_KEY:read}), read);
  assert.equal(readRunpodApiKey({RUNPOD_API_KEY:job,RUNPOD_READ_API_KEY:read}), job);
  assert.equal(readRunpodApiKey({RUNPOD_READ_API_KEY:read}), '');
  assert.equal(readRunpodReadApiKey({RUNPOD_API_KEY:job,RUNPOD_READ_API_KEY:'invalid'}), '');
});

test('owner submit, status and cancel use the owner credential', async () => {
  const canary = 'canary-' + 'a'.repeat(32);
  const owner = 'owner-' + 'b'.repeat(32);
  const digest = 'sha256:' + 'a'.repeat(64);
  const env = {RUNPOD_API_KEY:canary,RUNPOD_OWNER_API_KEY:owner,
    OWNER_RUNPOD_ENDPOINT_ID:'endpoint123',OWNER_RUNPOD_WORKER_IMAGE:`example/image@${digest}`};
  const seen = [];
  const fetchImpl = async (url, init) => {
    seen.push({url,authorization:init.headers.authorization});
    return new Response(JSON.stringify({id:'job123'}),{status:200});
  };
  await createOwnerRunpodSender(env,{fetchImpl})('endpoint123',{input:{plan:{image_digest:digest,runtime_seconds:5}}});
  await createOwnerRunpodStatusReader(env,{fetchImpl})('endpoint123','job123');
  await createOwnerRunpodCancelSender(env,{fetchImpl})('endpoint123','job123');
  assert.equal(seen.length,3);
  assert.ok(seen.every(request => request.authorization === `Bearer ${owner}`));
  assert.throws(() => createOwnerRunpodSender({...env,RUNPOD_OWNER_API_KEY:'invalid'},{fetchImpl}), /NOT_CONFIGURED/);
});

test('owner job credential is isolated and invalid explicit values fail closed', () => {
  const canary = 'canary-' + 'a'.repeat(32);
  const owner = 'owner-' + 'b'.repeat(32);
  assert.equal(readOwnerRunpodApiKey({RUNPOD_API_KEY:canary}), '');
  assert.equal(readOwnerRunpodApiKey({RUNPOD_API_KEY:canary,RUNPOD_OWNER_API_KEY:owner}), owner);
  assert.equal(readRunpodApiKey({RUNPOD_API_KEY:canary,RUNPOD_OWNER_API_KEY:owner}), canary);
  assert.equal(readOwnerRunpodApiKey({RUNPOD_API_KEY:canary,RUNPOD_OWNER_API_KEY:'invalid'}), '');
});

test('removing or aliasing a key never redirects owner operations to another role', () => {
  const k='fixture-'+'x'.repeat(32);
  for (const env of [
    {RUNPOD_API_KEY:k}, {RUNPOD_API_KEY:k,RUNPOD_READ_API_KEY:null,RUNPOD_OWNER_API_KEY:null},
    {RUNPOD_API_KEY:k,RUNPOD_READ_API_KEY:k,RUNPOD_OWNER_API_KEY:k},
    {RUNPOD_READ_API_KEY:k,RUNPOD_OWNER_API_KEY:k}
  ]) {
    assert.equal(readOwnerRunpodApiKey(env),'');
    assert.equal(readRunpodReadApiKey(env),'');
  }
});
