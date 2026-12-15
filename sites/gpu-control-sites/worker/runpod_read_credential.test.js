import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readOwnerRunpodApiKey, readRunpodApiKey, readRunpodReadApiKey } from './runpod_configuration.js';

test('read-only credential is separate from job execution and fails closed when invalid', () => {
  const job = 'job-' + 'a'.repeat(32);
  const read = 'read-' + 'b'.repeat(32);
  assert.equal(readRunpodReadApiKey({RUNPOD_API_KEY:job}), job);
  assert.equal(readRunpodReadApiKey({RUNPOD_API_KEY:job,RUNPOD_READ_API_KEY:read}), read);
  assert.equal(readRunpodApiKey({RUNPOD_API_KEY:job,RUNPOD_READ_API_KEY:read}), job);
  assert.equal(readRunpodApiKey({RUNPOD_READ_API_KEY:read}), '');
  assert.equal(readRunpodReadApiKey({RUNPOD_API_KEY:job,RUNPOD_READ_API_KEY:'invalid'}), '');
});

test('owner job credential is isolated and invalid explicit values fail closed', () => {
  const canary = 'canary-' + 'a'.repeat(32);
  const owner = 'owner-' + 'b'.repeat(32);
  assert.equal(readOwnerRunpodApiKey({RUNPOD_API_KEY:canary}), canary);
  assert.equal(readOwnerRunpodApiKey({RUNPOD_API_KEY:canary,RUNPOD_OWNER_API_KEY:owner}), owner);
  assert.equal(readRunpodApiKey({RUNPOD_API_KEY:canary,RUNPOD_OWNER_API_KEY:owner}), canary);
  assert.equal(readOwnerRunpodApiKey({RUNPOD_API_KEY:canary,RUNPOD_OWNER_API_KEY:'invalid'}), '');
});
