import { canonicalJson } from './canonical_json.js';
import { ownerProviderBindingDigest } from './owner_provider_dispatch.js';

// Only call with the authenticated, server-loaded plan and the response to a
// signed adapter status request. Never accept this binding from an MCP caller.
export async function recordOwnerKaggleStageReceipt(db, owner, runId, fingerprint, plan, binding, now) {
  const keys = ['commit','dataset_id','dependencies_lock','entrypoint','kernel_id','lock_sha256',
    'manifest_sha256','repository','runner_sha256','runtime_seconds','source_sha256','wheelhouse_sha256'];
  if (!binding || typeof binding !== 'object' || Array.isArray(binding) ||
      Object.keys(binding).sort().join(',') !== keys.join(',') ||
      !plan || plan.provider !== 'kaggle' || plan.execution_kind !== 'owner_selected_python' ||
      binding.repository !== plan.repository || binding.commit !== plan.commit ||
      binding.manifest_sha256 !== plan.manifest_sha256 || binding.lock_sha256 !== plan.lock_sha256 ||
      binding.dependencies_lock !== plan.dependencies_lock || binding.entrypoint !== plan.command?.[1] ||
      binding.runtime_seconds !== plan.runtime_seconds ||
      binding.dataset_id !== `${plan.kaggle_owner}/gc-source-${runId}` ||
      binding.kernel_id !== `${plan.kaggle_owner}/gc-run-${runId}` ||
      !Number.isSafeInteger(now) || now < 0 ||
      !['source_sha256','wheelhouse_sha256','runner_sha256'].every(k => /^[a-f0-9]{64}$/.test(binding[k] || '')))
    throw new Error('OWNER_PROVIDER_BINDING_INVALID');
  const identity = { owner, runId, fingerprint, operation: 'kaggle_dataset_create',
    datasetId: binding.dataset_id, datasetVersion: null, now };
  const descriptor = { resource: binding.dataset_id, source_sha256: binding.source_sha256,
    wheelhouse_sha256: binding.wheelhouse_sha256 };
  const digest = await ownerProviderBindingDigest(identity, descriptor);
  const encoded = canonicalJson(binding);
  await db.prepare(`INSERT INTO owner_kaggle_stage_receipts(plan_id,owner_id,fingerprint,dataset_binding_sha256,binding_json,created_at)
    SELECT id,owner_id,fingerprint,?,?,? FROM training_plans p
    WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND p.dispatch_claimed_at IS NOT NULL
      AND p.dispatch_rejection IS NULL AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL
      AND p.provider_result_json IS NULL AND p.cleanup_confirmed_at IS NULL
      AND json_extract(p.plan_json,'$.provider')='kaggle'
      AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
      AND NOT EXISTS (SELECT 1 FROM owner_provider_operation_claims c WHERE c.plan_id=p.id)
    ON CONFLICT(plan_id) DO NOTHING`).bind(digest, encoded, now, runId, owner, fingerprint).run();
  const row = await db.prepare(`SELECT r.dataset_binding_sha256,r.binding_json FROM owner_kaggle_stage_receipts r
    JOIN training_plans p ON p.id=r.plan_id AND p.owner_id=r.owner_id AND p.fingerprint=r.fingerprint
    WHERE r.plan_id=? AND r.owner_id=? AND r.fingerprint=? AND p.dispatch_claimed_at IS NOT NULL
      AND p.dispatch_rejection IS NULL AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL
      AND p.provider_result_json IS NULL AND p.cleanup_confirmed_at IS NULL
      AND NOT EXISTS (SELECT 1 FROM owner_provider_operation_claims c WHERE c.plan_id=p.id)`)
    .bind(runId, owner, fingerprint).first();
  if (!row || row.dataset_binding_sha256 !== digest || row.binding_json !== encoded)
    throw new Error('OWNER_PROVIDER_BINDING_INVALID');
  return { dataset_binding_sha256: digest };
}

/** Record only a stopped stage reported with the already-bound stage result. */
export async function recordOwnerKaggleStageStop(db, owner, runId, fingerprint, plan, stageStop, now) {
  if (!stageStop || typeof stageStop !== 'object' || Array.isArray(stageStop) ||
      Object.keys(stageStop).sort().join(',') !== 'commit,exit_code,sandbox_id' ||
      typeof stageStop.sandbox_id !== 'string' || !/^sb-[A-Za-z0-9]{8,128}$/.test(stageStop.sandbox_id) ||
      stageStop.commit !== plan?.commit || stageStop.exit_code !== 0 || !Number.isSafeInteger(now) || now < 0)
    throw new Error('STAGE_STOP_INVALID');
  await db.prepare(`INSERT INTO owner_kaggle_stage_stops(plan_id,owner_id,fingerprint,sandbox_id,source_commit,observed_at)
    SELECT p.id,p.owner_id,p.fingerprint,?,?,? FROM training_plans p JOIN owner_kaggle_stage_receipts r
      ON r.plan_id=p.id AND r.owner_id=p.owner_id AND r.fingerprint=p.fingerprint
    WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND p.dispatch_claimed_at IS NOT NULL
      AND p.dispatch_rejection IS NULL AND json_extract(p.plan_json,'$.provider')='kaggle'
      AND json_extract(p.plan_json,'$.commit')=?
    ON CONFLICT(plan_id) DO NOTHING`).bind(stageStop.sandbox_id,stageStop.commit,now,runId,owner,fingerprint,stageStop.commit).run();
  const row=await db.prepare(`SELECT sandbox_id,source_commit FROM owner_kaggle_stage_stops
    WHERE plan_id=? AND owner_id=? AND fingerprint=?`).bind(runId,owner,fingerprint).first();
  if (!row || row.sandbox_id !== stageStop.sandbox_id || row.source_commit !== stageStop.commit)
    throw new Error('STAGE_STOP_INVALID');
  return true;
}
