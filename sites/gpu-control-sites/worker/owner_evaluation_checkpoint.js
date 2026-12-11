import { sha256Hex } from './sha256.js';

/** Select only a persisted, cleanup-confirmed checkpoint for this owner.
 * This is a plan input, not a checkpoint download or a deserialization check. */
export async function resolveOwnerEvaluationCheckpoint(db, owner, runId) {
  if (typeof runId !== 'string' || !/^[a-f0-9]{32}$/.test(runId)) throw new Error('INVALID_ARGUMENTS');
  const row = await db.prepare(`SELECT fingerprint, plan_json, provider_result_json, dispatch_claimed_at,
      dispatch_rejection, cleanup_confirmed_at FROM training_plans WHERE owner_id=? AND id=?`)
    .bind(owner, runId).first();
  if (!row) throw new Error('CHECKPOINT_SOURCE_NOT_FOUND');
  let plan, result;
  try {
    if (!/^[a-f0-9]{64}$/.test(row.fingerprint || '') || typeof row.plan_json !== 'string' ||
        row.plan_json.length > 65536 || await sha256Hex(JSON.stringify([owner, row.plan_json])) !== row.fingerprint ||
        typeof row.provider_result_json !== 'string' || row.provider_result_json.length > 65536 ||
        row.dispatch_claimed_at == null || row.dispatch_rejection != null ||
        !Number.isSafeInteger(row.cleanup_confirmed_at) || row.cleanup_confirmed_at < 1) throw new Error();
    plan = JSON.parse(row.plan_json); result = JSON.parse(row.provider_result_json);
  } catch { throw new Error('CHECKPOINT_SOURCE_NOT_READY'); }
  const checkpoint = result?.checkpoint;
  if (plan?.execution_kind !== 'owner_selected_python' || !['modal','kaggle'].includes(plan.provider) ||
      typeof plan.commit !== 'string' || !/^[a-f0-9]{40}$/.test(plan.commit) ||
      !(result?.state === 'succeeded' || result?.state === 'completed_gpu_unverified' &&
        plan.provider === 'kaggle' && result.gpu_used === null && result.exit_code === 0) ||
      !checkpoint || checkpoint.filename !== 'checkpoint.pt' ||
      !Number.isSafeInteger(checkpoint.size_bytes) || checkpoint.size_bytes < 1 || checkpoint.size_bytes > 1024 ** 3 ||
      typeof checkpoint.sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(checkpoint.sha256))
    throw new Error('CHECKPOINT_SOURCE_NOT_READY');
  return { run_id:runId, provider:plan.provider, plan_fingerprint:row.fingerprint, source_commit:plan.commit,
    size_bytes:checkpoint.size_bytes, sha256:checkpoint.sha256 };
}
