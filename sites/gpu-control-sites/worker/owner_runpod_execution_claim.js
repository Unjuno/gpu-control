// Internal persistence primitives only: callers MUST authenticate the worker
// and validate the complete immutable worker envelope before registration.
// These functions are not an MCP endpoint or a provider transport.
const HEX32 = /^[a-f0-9]{32}$/;
const HEX64 = /^[a-f0-9]{64}$/;

function validate(value) {
  if (!value || typeof value.owner !== 'string' || value.owner.length < 1 || value.owner.length > 256 ||
      !HEX32.test(value.runId) || !HEX64.test(value.planFingerprint) ||
      !HEX64.test(value.workerFingerprint) || !HEX64.test(value.ownerBindingSha256) ||
      !Number.isSafeInteger(value.now) || value.now < 0) throw new Error('RUNPOD_CLAIM_INVALID');
}

/** Bind the authenticated, validated worker envelope to an already dispatched
 * exact owner plan. Concurrent registration cannot replace the first binding. */
export async function registerOwnerRunpodExecution(db, value) {
  validate(value);
  const { owner, runId, planFingerprint, workerFingerprint, ownerBindingSha256, now } = value;
  const result = await db.prepare(`INSERT INTO owner_runpod_execution_claims
    (plan_id,owner_id,plan_fingerprint,worker_fingerprint,owner_binding_sha256,registered_at)
    SELECT p.id,p.owner_id,p.fingerprint,?,?,? FROM training_plans p
    JOIN training_authorizations a ON a.plan_id=p.id AND a.owner_id=p.owner_id AND a.fingerprint=p.fingerprint
    WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND json_valid(p.plan_json)
      AND json_extract(p.plan_json,'$.provider')='runpod_gpu'
      AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
      AND p.dispatch_claimed_at IS NOT NULL AND p.dispatch_rejection IS NULL
      AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL
      AND p.provider_result_json IS NULL AND p.cleanup_confirmed_at IS NULL
      AND a.authorized_by=p.owner_id AND a.consumed_at=p.dispatch_claimed_at
      AND a.authorized_at IS NOT NULL AND a.authorized_at<=p.dispatch_claimed_at
      AND a.expires_at>p.dispatch_claimed_at
    ON CONFLICT(plan_id) DO NOTHING RETURNING plan_id`)
    .bind(workerFingerprint,ownerBindingSha256,now,runId,owner,planFingerprint).first();
  return Boolean(result);
}

/** Claim exactly once across all workers. Ambiguous replies stay claimed. */
export async function claimOwnerRunpodExecution(db, value) {
  validate(value);
  const { owner, runId, planFingerprint, workerFingerprint, ownerBindingSha256, now } = value;
  const result = await db.prepare(`UPDATE owner_runpod_execution_claims SET claimed_at=?
    WHERE plan_id=? AND owner_id=? AND plan_fingerprint=? AND worker_fingerprint=?
      AND owner_binding_sha256=? AND claimed_at IS NULL AND registered_at<=?
      AND EXISTS (SELECT 1 FROM training_plans p WHERE p.id=owner_runpod_execution_claims.plan_id
        AND p.owner_id=owner_runpod_execution_claims.owner_id AND p.fingerprint=owner_runpod_execution_claims.plan_fingerprint
        AND json_valid(p.plan_json) AND json_extract(p.plan_json,'$.provider')='runpod_gpu'
        AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python' AND p.dispatch_claimed_at IS NOT NULL
        AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL AND p.dispatch_rejection IS NULL
        AND p.provider_result_json IS NULL AND p.cleanup_confirmed_at IS NULL
        AND EXISTS (SELECT 1 FROM training_authorizations a WHERE a.plan_id=p.id AND a.owner_id=p.owner_id
          AND a.fingerprint=p.fingerprint AND a.authorized_by=p.owner_id AND a.consumed_at=p.dispatch_claimed_at
          AND a.authorized_at IS NOT NULL AND a.authorized_at<=p.dispatch_claimed_at AND a.expires_at>p.dispatch_claimed_at))
    RETURNING plan_id`).bind(now,runId,owner,planFingerprint,workerFingerprint,ownerBindingSha256,now).first();
  return Boolean(result);
}
