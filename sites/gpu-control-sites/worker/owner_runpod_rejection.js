// A pre-create rejection can release the CPU reservation. If the CPU
// stager ran, keep the reservation even on a verified no-send outcome.
// Neither outcome may coexist with downstream activity.
export async function recordOwnerRunpodSourceRejection(db, owner, runId, fingerprint, reason) {
  const staged=reason==='RUNPOD_DEPENDENCY_SIZE_EXCEEDED';
  if ((!staged && reason !== 'OWNER_RUNPOD_SOURCE_ADMISSION_DISABLED') || typeof owner !== 'string' || !owner ||
      !/^[a-f0-9]{32}$/.test(runId || '') || !/^[a-f0-9]{64}$/.test(fingerprint || ''))
    throw new Error('INVALID_ARGUMENTS');
  const noWork = `NOT EXISTS (SELECT 1 FROM owner_runpod_source_stages s WHERE s.plan_id=training_plans.id)
    AND NOT EXISTS (SELECT 1 FROM owner_runpod_input_descriptions d WHERE d.plan_id=training_plans.id)
    AND NOT EXISTS (SELECT 1 FROM owner_runpod_upload_stages u WHERE u.plan_id=training_plans.id)
    AND NOT EXISTS (SELECT 1 FROM owner_runpod_execution_claims c WHERE c.plan_id=training_plans.id)
    AND NOT EXISTS (SELECT 1 FROM owner_runpod_claim_credentials c WHERE c.plan_id=training_plans.id)
    AND NOT EXISTS (SELECT 1 FROM owner_runpod_inputs i WHERE i.plan_id=training_plans.id)
    AND NOT EXISTS (SELECT 1 FROM owner_runpod_submissions s WHERE s.plan_id=training_plans.id)`;
  const update=db.prepare(`UPDATE training_plans SET dispatch_rejection=? WHERE owner_id=? AND id=? AND fingerprint=?
    AND dispatch_claimed_at IS NOT NULL AND (dispatch_rejection IS NULL OR dispatch_rejection=?)
    ${staged ? `AND provider_result_json IS NULL AND provider_observation_json IS NULL AND cancelled_at IS NULL
      AND cancel_requested_at IS NULL AND cleanup_confirmed_at IS NULL
      AND EXISTS (SELECT 1 FROM training_authorizations a WHERE a.plan_id=training_plans.id
        AND a.owner_id=training_plans.owner_id AND a.fingerprint=training_plans.fingerprint
        AND a.authorized_by=training_plans.owner_id AND a.consumed_at=training_plans.dispatch_claimed_at
        AND a.provider='runpod_gpu')
      AND EXISTS (SELECT 1 FROM modal_compute_budget_reservations b WHERE b.run_id=training_plans.id
        AND b.source='owner_selected_training' AND b.plan_fingerprint=training_plans.fingerprint
        AND b.reserved_microusd=json_extract(training_plans.plan_json,'$.estimated_staging_cost_microusd'))` : ''}
    AND json_extract(plan_json,'$.provider')='runpod_gpu'
    AND json_extract(plan_json,'$.execution_kind')='owner_selected_python' AND ${noWork}`)
    .bind(reason,owner,runId,fingerprint,reason);
  if (staged) return (await update.run())?.meta?.changes===1;
  const release=db.prepare(`DELETE FROM modal_compute_budget_reservations WHERE run_id=?
    AND source='owner_selected_training' AND plan_fingerprint=? AND EXISTS
    (SELECT 1 FROM training_plans WHERE owner_id=? AND id=? AND fingerprint=? AND dispatch_rejection=? AND ${noWork})`)
    .bind(runId,fingerprint,owner,runId,fingerprint,reason);
  const results=await db.batch([update,release]);
  return results?.[0]?.meta?.changes===1;
}
