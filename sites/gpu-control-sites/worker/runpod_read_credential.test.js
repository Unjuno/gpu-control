import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readRunpodApiKey, readRunpodReadApiKey } from './runpod_configuration.js';

test('read-only credential is separate from job execution and fails closed when invalid', () => {
  const job = 'job-' + 'a'.repeat(32);
  const read = 'read-' + 'b'.repeat(32);
  assert.equal(readRunpodReadApiKey({RUNPOD_API_KEY:job}), job);
  assert.equal(readRunpodReadApiKey({RUNPOD_API_KEY:job,RUNPOD_READ_API_KEY:read}), read);
  assert.equal(readRunpodApiKey({RUNPOD_API_KEY:job,RUNPOD_READ_API_KEY:read}), job);
  assert.equal(readRunpodApiKey({RUNPOD_READ_API_KEY:read}), '');
  assert.equal(readRunpodReadApiKey({RUNPOD_API_KEY:job,RUNPOD_READ_API_KEY:'invalid'}), '');
});
