import { sha256Hex } from './sha256.js';
import { loadOwnerKaggleChunkContext } from './owner_kaggle_receipt.js';
import { readVerifiedOwnerKaggleExport } from './owner_kaggle_export_receipt.js';

/** Bind a persisted checkpoint to this owner without inferring cleanup.
 * This is a plan input, not a download or a deserialization check. */
export async function resolveOwnerEvaluationCheckpoint(db, owner, runId, {allowKaggleEarlyRead=false,
  allowVerifiedExport=false, now=Math.floor(Date.now()/1000)}={}) {
  if (typeof runId !== 'string' || !/^[a-f0-9]{32}$/.test(runId)) throw new Error('INVALID_ARGUMENTS');
  const row = await db.prepare(`SELECT fingerprint, plan_json, provider_result_json, dispatch_claimed_at,
      dispatch_rejection, cleanup_confirmed_at FROM training_plans WHERE owner_id=? AND id=?`)
    .bind(owner, runId).first();
  if (!row) throw new Error('CHECKPOINT_SOURCE_NOT_FOUND');
  // A completed owner-bound export can prove checkpoint bytes even if the
  // source run only has a partial result. It cannot prove GPU or run cleanup.
  if (row.provider_result_json===null && allowVerifiedExport===true) {
    let exported;
    try { exported=await readVerifiedOwnerKaggleExport(db,owner,runId); }
    catch { throw new Error('CHECKPOINT_SOURCE_NOT_READY'); }
    if (!exported || exported.plan_fingerprint!==row.fingerprint) throw new Error('CHECKPOINT_SOURCE_NOT_READY');
    const a=exported.artifact;
    return {reference:{run_id:runId,provider:'kaggle',plan_fingerprint:row.fingerprint,
      source_commit:a.source_sha,size_bytes:a.size_bytes,sha256:a.sha256},
      cleanup_state:Number.isSafeInteger(row.cleanup_confirmed_at) && row.cleanup_confirmed_at>=1 ? 'confirmed' : 'unknown'};
  }
  let plan, result;
  try {
    if (!/^[a-f0-9]{64}$/.test(row.fingerprint || '') || typeof row.plan_json !== 'string' ||
        row.plan_json.length > 65536 || await sha256Hex(JSON.stringify([owner, row.plan_json])) !== row.fingerprint ||
        typeof row.provider_result_json !== 'string' || row.provider_result_json.length > 65536 ||
        row.dispatch_claimed_at == null || row.dispatch_rejection != null) throw new Error();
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
  const confirmed = Number.isSafeInteger(row.cleanup_confirmed_at) && row.cleanup_confirmed_at >= 1;
  if (!confirmed) {
    if (row.cleanup_confirmed_at !== null || plan.provider !== 'kaggle' || allowKaggleEarlyRead !== true ||
        result.state !== 'completed_gpu_unverified' || result.gpu_used !== null || result.exit_code !== 0)
      throw new Error('CHECKPOINT_SOURCE_NOT_READY');
    try {
      const context=await loadOwnerKaggleChunkContext(db,owner,runId,'checkpoint',now,true);
      if (context.fingerprint !== row.fingerprint || context.commit !== plan.commit ||
          context.descriptor.size_bytes !== checkpoint.size_bytes || context.descriptor.sha256 !== checkpoint.sha256)
        throw new Error();
    } catch { throw new Error('CHECKPOINT_SOURCE_NOT_READY'); }
  }
  return { reference: { run_id:runId, provider:plan.provider, plan_fingerprint:row.fingerprint, source_commit:plan.commit,
    size_bytes:checkpoint.size_bytes, sha256:checkpoint.sha256 }, cleanup_state: confirmed ? 'confirmed' : 'unknown' };
}
