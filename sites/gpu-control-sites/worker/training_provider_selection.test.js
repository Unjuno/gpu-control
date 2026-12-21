import test from 'node:test';
import assert from 'node:assert/strict';
import { normalizeTrainingArguments, validTrainingToolArguments } from './training_input_contract.js';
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

test('a RunPod request is accepted but cannot silently select Modal or submit', async () => {
  assert.equal(validTrainingToolArguments('training_preview',
    {registration_id:'a'.repeat(32),provider:'runpod_gpu'}, {}),true);
  assert.equal(validTrainingToolArguments('training_register',
    {repository:'owner/model',provider:'runpod_gpu'}, {}),true);
  assert.equal(validTrainingToolArguments('training_preview', {
    registration_id:'a'.repeat(32),provider:'runpod_gpu',execution_spec_id:'b'.repeat(32),
    runtime_seconds:120,max_cost_microusd:10000 },{}),true);
  const result = await previewTrainingPlan({ DB: null }, 'owner',
    { registration_id: 'a'.repeat(32), provider: 'runpod_gpu' });
  assert.equal(result.status, 'blocked');
  assert.equal(result.blocking_reason, 'OWNER_RUNPOD_ADAPTER_NOT_READY');
  assert.equal(result.machine_state.provider, 'runpod_gpu');
  assert.equal(result.machine_state.paid_fallback_allowed, false);
  assert.deepEqual(result.next_allowed_actions, []);
});

test('runtime package selection is bounded, explicit, and Kaggle-only', () => {
  const base={registration_id:'a'.repeat(32),provider:'kaggle'};
  assert.equal(validTrainingToolArguments('training_preview',{...base,kaggle_runtime_package_names:['torch','triton']},{}),true);
  for (const names of [[],['torch','torch'],['Torch'],['torch;command'],Array.from({length:33},(_,i)=>`pkg-${i}`)])
    assert.equal(validTrainingToolArguments('training_preview',{...base,kaggle_runtime_package_names:names},{}),false);
  for (const provider of ['modal','huggingface_space','runpod_gpu'])
    assert.equal(validTrainingToolArguments('training_preview',{...base,provider,kaggle_runtime_package_names:['torch']},{}),false);
});

test('duration-only ZeroGPU preview and prepare default to a zero provider ceiling',()=>{
  for(const name of ['training_preview','training_prepare']){
    const input={provider:'huggingface_space',registration_id:'a'.repeat(32),runtime_seconds:30};
    const normalized=normalizeTrainingArguments(name,input,{});
    assert.equal(normalized.max_cost_microusd,0);
    assert.equal(validTrainingToolArguments(name,normalized,{}),true);
    assert.equal(input.max_cost_microusd,undefined);
    for(const provider of ['modal','kaggle','runpod_gpu']){
      const other=normalizeTrainingArguments(name,{...input,provider},{});
      assert.equal(other.max_cost_microusd,undefined);
      assert.equal(validTrainingToolArguments(name,other,{}),false);
    }
    const invalid=normalizeTrainingArguments(name,{...input,max_cost_microusd:null},{});
    assert.equal(validTrainingToolArguments(name,invalid,{}),false);
  }
});
