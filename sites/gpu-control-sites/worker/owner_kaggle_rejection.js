const REASONS = new Set(['OWNER_KAGGLE_STAGE_IMAGE_MISMATCH', 'OWNER_KAGGLE_PIPELINE_NOT_READY']);

// The adapter first writes a one-shot owner/run/plan tombstone before returning
// this rejection. D1 conditionally records it and releases only this run's
// staging reservation; a provider claim means the outcome is not safe to close.
export async function recordOwnerKaggleStageRejection(db, owner, runId, fingerprint, reason) {
  if (!REASONS.has(reason) || typeof owner !== 'string' || !/^[a-f0-9]{32}$/.test(runId || '') ||
      !/^[a-f0-9]{64}$/.test(fingerprint || '')) throw new Error('INVALID_ARGUMENTS');
  const update = db.prepare(`UPDATE training_plans SET dispatch_rejection=?
    WHERE owner_id=? AND id=? AND fingerprint=? AND dispatch_claimed_at IS NOT NULL
      AND (dispatch_rejection IS NULL OR dispatch_rejection=?)
      AND json_extract(plan_json, '$.provider')='kaggle'
      AND json_extract(plan_json, '$.execution_kind')='owner_selected_python'
      AND NOT EXISTS (SELECT 1 FROM owner_provider_operation_claims c WHERE c.plan_id=training_plans.id)`)
    .bind(reason, owner, runId, fingerprint, reason);
  const release = db.prepare(`DELETE FROM modal_compute_budget_reservations
    WHERE run_id=? AND source='owner_selected_training' AND plan_fingerprint=?
      AND EXISTS (SELECT 1 FROM training_plans p WHERE p.owner_id=? AND p.id=? AND p.fingerprint=?
        AND p.dispatch_rejection=? AND NOT EXISTS (SELECT 1 FROM owner_provider_operation_claims c WHERE c.plan_id=p.id))`)
    .bind(runId, fingerprint, owner, runId, fingerprint, reason);
  const results = await db.batch([update, release]);
  return results?.[0]?.meta?.changes === 1;
}
