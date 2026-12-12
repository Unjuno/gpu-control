import test from 'node:test';
import assert from 'node:assert/strict';
import { submitTrainingPlan } from './training_submit.js';

test('an unsupported provider cannot enter the Modal dispatch path', async () => {
  const plan = { provider: 'runpod_gpu', execution_kind: 'owner_selected_python' };
  const row = { plan_json: JSON.stringify(plan), dispatch_claimed_at: null };
  let queries = 0;
  const env = { MAP_TRAINING_CONTROL_PLANE_SHA: 'a'.repeat(40), DB: {
    prepare() { queries++; return { bind() { return { first: async () => row }; } }; },
  } };
  const result = await submitTrainingPlan(env, 'owner', {
    run_id: 'b'.repeat(32), plan_fingerprint: 'c'.repeat(64), approved_plan: plan,
  }, async () => assert.fail('provider must not be called'), () => true,
  async () => assert.fail('source credential must not be requested'));
  assert.equal(result.blocking_reason, 'TRAINING_PROVIDER_NOT_READY');
  assert.equal(result.machine_state.provider, 'runpod_gpu');
  assert.equal(queries, 1);
});
