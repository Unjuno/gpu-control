import test from 'node:test';
import assert from 'node:assert/strict';
import { validTrainingToolArguments } from './training_input_contract.js';
import { previewTrainingPlan } from './training_preview.js';
import { prepareTrainingPlan } from './training_prepare.js';

test('an explicitly selected unavailable free provider never falls back to Modal', async () => {
  for (const provider of ['kaggle', 'huggingface_space']) {
    const args = { registration_id: 'a'.repeat(32), provider, runtime_seconds: 60, max_cost_microusd: 0 };
    assert.equal(validTrainingToolArguments('training_preview', args, {}), true);
    const result = await previewTrainingPlan({ DB: null }, 'owner', args);
    assert.equal(result.status, 'blocked');
    assert.equal(result.blocking_reason, 'OWNER_SELECTED_PROVIDER_NOT_READY');
    assert.equal(result.machine_state.provider, provider);
    assert.equal(result.machine_state.paid_fallback_allowed, false);
    assert.equal(result.next_allowed_actions.includes('training_submit'), false);
    const prepared = await prepareTrainingPlan({ DB: null }, 'owner', { ...args, idempotency_key: 'k'.repeat(16) });
    assert.equal(prepared.status, 'blocked');
    assert.equal(prepared.blocking_reason, 'OWNER_SELECTED_PROVIDER_NOT_READY');
  }
});

test('provider selection preserves existing Modal bounds and rejects unknown providers', () => {
  const registration_id = 'a'.repeat(32);
  assert.equal(validTrainingToolArguments('training_preview', { registration_id }, {}), true);
  assert.equal(validTrainingToolArguments('training_preview', { registration_id, provider: 'unknown' }, {}), false);
  assert.equal(validTrainingToolArguments('training_preview', { registration_id, provider: 'modal',
    runtime_seconds: 60, max_cost_microusd: 0 }, {}), false);
});
