import { utcMonthKey } from './provider_budget_policy.js';

// Internal only. This is a durable read-operation fence, not an MCP tool and
// not authorization to create a Sandbox. The exact plan must reserve the cost
// of verification before this claim is admitted. A returned existing claim
// is recovery evidence only, never authority to start another Sandbox.
// The sending transition below rechecks these conditions and cancellation.
export async function claimKaggleDatasetVerification(db, identity) {
  const { owner, runId, fingerprint, bindingSha256, datasetId, now } = identity ?? {};
  if (typeof owner !== 'string' || !owner || owner.length > 256 ||
      !/^[a-f0-9]{32}$/.test(runId || '') || !/^[a-f0-9]{64}$/.test(fingerprint || '') ||
      !/^[a-f0-9]{64}$/.test(bindingSha256 || '') || typeof datasetId !== 'string' ||
      !/^[A-Za-z0-9][A-Za-z0-9_-]{0,49}\/gc-source-[a-f0-9]{32}$/.test(datasetId) ||
      !datasetId.endsWith(`/gc-source-${runId}`) || !Number.isSafeInteger(now) || now < 0)
    throw new Error('KAGGLE_VERIFICATION_IDENTITY_INVALID');
  const eligibility = verificationEligibilitySql();
  const inserted = await db.prepare(`INSERT INTO owner_kaggle_dataset_verifications
      (plan_id,owner_id,fingerprint,binding_sha256,dataset_id,dataset_version,state,created_at,updated_at)
    SELECT ?,?,?,?,?,1,'claimed',?,?
    WHERE EXISTS (SELECT 1${eligibility})
    ON CONFLICT(plan_id) DO NOTHING RETURNING state`)
    .bind(runId,owner,fingerprint,bindingSha256,datasetId,now,now,
      utcMonthKey(now),runId,owner,fingerprint,bindingSha256,datasetId,now).first();
  if (inserted) return { created:true, state:'claimed' };
  const existing = await db.prepare(`SELECT state FROM owner_kaggle_dataset_verifications
    WHERE plan_id=? AND owner_id=? AND fingerprint=? AND binding_sha256=? AND dataset_id=? AND dataset_version=1`)
    .bind(runId,owner,fingerprint,bindingSha256,datasetId).first();
  return existing ? { created:false, state:existing.state } : null;
}

// A separate compare-and-set gates the only future Sandbox creation. A lost
// response or an already-sending claim is recovery-only, never a new send.
export async function beginKaggleDatasetVerification(db, identity) {
  const { owner, runId, fingerprint, bindingSha256, datasetId, now } = identity ?? {};
  if (typeof owner !== 'string' || !owner || owner.length > 256 ||
      !/^[a-f0-9]{32}$/.test(runId || '') || !/^[a-f0-9]{64}$/.test(fingerprint || '') ||
      !/^[a-f0-9]{64}$/.test(bindingSha256 || '') || typeof datasetId !== 'string' ||
      !/^[A-Za-z0-9][A-Za-z0-9_-]{0,49}\/gc-source-[a-f0-9]{32}$/.test(datasetId) ||
      !datasetId.endsWith(`/gc-source-${runId}`) || !Number.isSafeInteger(now) || now < 0)
    throw new Error('KAGGLE_VERIFICATION_IDENTITY_INVALID');
  return await db.prepare(`UPDATE owner_kaggle_dataset_verifications SET state='sending',updated_at=?
    WHERE plan_id=? AND owner_id=? AND fingerprint=? AND binding_sha256=? AND dataset_id=?
      AND dataset_version=1 AND state='claimed' AND updated_at<=?
      AND EXISTS (SELECT 1${verificationEligibilitySql()}) RETURNING state`)
    .bind(now,runId,owner,fingerprint,bindingSha256,datasetId,now,
      utcMonthKey(now),runId,owner,fingerprint,bindingSha256,datasetId,now).first();
}

// Persist only authenticated, exact verifier observations. A stopped verifier
// proves neither that other resources were removed nor that run cleanup passed.
export async function recordKaggleVerificationObservation(db, identity, descriptor, observed) {
  const { owner, runId, fingerprint, bindingSha256, datasetId, now } = identity ?? {};
  if (typeof owner !== 'string' || !owner || owner.length > 256 ||
      !/^[a-f0-9]{32}$/.test(runId || '') || !/^[a-f0-9]{64}$/.test(fingerprint || '') ||
      !/^[a-f0-9]{64}$/.test(bindingSha256 || '') ||
      typeof datasetId !== 'string' || !datasetId.endsWith(`/gc-source-${runId}`) ||
      !Number.isSafeInteger(now) || now < 0 || descriptor?.resource !== datasetId ||
      !/^[a-f0-9]{64}$/.test(descriptor?.source_sha256 || '') ||
      !/^[a-f0-9]{64}$/.test(descriptor?.wheelhouse_sha256 || '') ||
      !observed || typeof observed !== 'object') return null;
  let state, sandboxId = null, stoppedAt = null, verifiedAt = null, notCreatedAt = null;
  if (observed.state === 'precreate_blocked') {
    if (observed.owner !== owner || observed.run_id !== runId || observed.fingerprint !== fingerprint ||
        observed.binding_sha256 !== bindingSha256 || observed.operation !== 'kaggle_dataset_verify') return null;
    state = 'uncertain'; notCreatedAt = now;
  } else if (observed.state === 'running' || observed.state === 'verified' || observed.state === 'stopped_unverified') {
    if (typeof observed.sandbox_id !== 'string' || !/^sb-[A-Za-z0-9]{8,128}$/.test(observed.sandbox_id)) return null;
    state = observed.state === 'verified' ? 'verified' : observed.state === 'stopped_unverified' ? 'uncertain' : 'sending';
    sandboxId = observed.sandbox_id;
    if (state === 'verified') {
      if (observed.sandbox_state !== 'stopped' || observed.cleanup !== 'unknown' ||
          observed.dataset_id !== datasetId || observed.dataset_version !== 1 ||
          observed.binding_sha256 !== bindingSha256 || observed.source_sha256 !== descriptor.source_sha256 ||
          observed.wheelhouse_sha256 !== descriptor.wheelhouse_sha256) return null;
      stoppedAt = now; verifiedAt = now;
    } else if (observed.state === 'stopped_unverified') {
      if (observed.binding_sha256 !== bindingSha256 || observed.cleanup !== 'unknown') return null;
      stoppedAt = now;
    }
  } else return null;
  return await db.prepare(`UPDATE owner_kaggle_dataset_verifications
    SET state=?, sandbox_id=COALESCE(sandbox_id,?), sandbox_stopped_at=?, verified_at=?,
        not_created_at=?, updated_at=?
    WHERE plan_id=? AND owner_id=? AND fingerprint=? AND binding_sha256=? AND dataset_id=?
      AND dataset_version=1 AND state='sending' AND updated_at<=?
      AND (sandbox_id IS NULL OR sandbox_id=?)
      AND (? IS NULL OR sandbox_id IS NULL) RETURNING state`)
    .bind(state,sandboxId,stoppedAt,verifiedAt,notCreatedAt,now,runId,owner,fingerprint,bindingSha256,
      datasetId,now,sandboxId,notCreatedAt).first();
}

function verificationEligibilitySql() {
  return `    FROM training_plans p JOIN owner_provider_operation_claims c ON c.plan_id=p.id
      AND c.owner_id=p.owner_id AND c.fingerprint=p.fingerprint AND c.operation='kaggle_dataset_create'
    JOIN owner_kaggle_sandboxes s ON s.plan_id=c.plan_id AND s.owner_id=c.owner_id
      AND s.fingerprint=c.fingerprint AND s.operation=c.operation AND s.binding_sha256=c.binding_sha256
    JOIN modal_compute_budget_reservations b ON b.run_id=p.id AND b.source='owner_selected_training'
      AND b.plan_fingerprint=p.fingerprint AND b.period_key=?
    JOIN modal_compute_budget_policy lim ON lim.scope='workspace'
    WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND c.binding_sha256=? AND c.dataset_id=?
      AND c.state IN ('sending','completed') AND (c.provider_version IS NULL OR c.provider_version=1)
      AND s.sandbox_id IS NOT NULL AND s.stopped_at IS NOT NULL AND s.not_created_at IS NULL
      AND p.dispatch_claimed_at IS NOT NULL AND p.dispatch_rejection IS NULL AND p.cancelled_at IS NULL
      AND p.cancel_requested_at IS NULL AND p.provider_result_json IS NULL AND p.cleanup_confirmed_at IS NULL
      AND json_valid(p.plan_json) AND json_type(p.plan_json,'$.quote_expires_at')='integer'
      AND json_extract(p.plan_json,'$.quote_expires_at')>?
      AND json_extract(p.plan_json,'$.provider')='kaggle'
      AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
      AND json_type(p.plan_json,'$.paid_fallback_allowed')='false'
      AND json_type(p.plan_json,'$.provider_max_cost_microusd')='integer'
      AND json_extract(p.plan_json,'$.provider_max_cost_microusd')=0
      AND json_extract(p.plan_json,'$.kaggle_owner') || '/gc-source-' || p.id=c.dataset_id
      AND json_type(p.plan_json,'$.dataset_verification_runtime_seconds')='integer'
      AND json_extract(p.plan_json,'$.dataset_verification_runtime_seconds') BETWEEN 30 AND 600
      AND json_type(p.plan_json,'$.staging_hourly_microusd')='integer'
      AND json_extract(p.plan_json,'$.staging_hourly_microusd') BETWEEN 1 AND 1000000000
      AND json_type(p.plan_json,'$.staging_runtime_seconds')='integer'
      AND json_extract(p.plan_json,'$.staging_runtime_seconds')=600
      AND json_type(p.plan_json,'$.dataset_upload_runtime_seconds')='integer'
      AND json_extract(p.plan_json,'$.dataset_upload_runtime_seconds') IN (60,300)
      AND json_type(p.plan_json,'$.kernel_push_runtime_seconds')='integer'
      AND json_extract(p.plan_json,'$.kernel_push_runtime_seconds')=60
      AND json_type(p.plan_json,'$.estimated_total_sandbox_cost_microusd')='integer'
      AND json_extract(p.plan_json,'$.estimated_total_sandbox_cost_microusd')=
        (json_extract(p.plan_json,'$.staging_hourly_microusd') *
         (660 + json_extract(p.plan_json,'$.dataset_upload_runtime_seconds') + json_extract(p.plan_json,'$.dataset_verification_runtime_seconds')) + 3239) / 3240
      AND json_type(p.plan_json,'$.max_cost_microusd')='integer'
      AND json_extract(p.plan_json,'$.max_cost_microusd') BETWEEN 1 AND 1000000
      AND json_type(p.plan_json,'$.staging_max_cost_microusd')='integer'
      AND json_extract(p.plan_json,'$.staging_max_cost_microusd')=json_extract(p.plan_json,'$.max_cost_microusd')
      AND json_extract(p.plan_json,'$.estimated_total_sandbox_cost_microusd') <= json_extract(p.plan_json,'$.max_cost_microusd')
      AND b.reserved_microusd=json_extract(p.plan_json,'$.max_cost_microusd')
      AND b.reserved_microusd<=lim.per_run_limit_microusd
      AND (SELECT COALESCE(SUM(x.reserved_microusd),0) FROM modal_compute_budget_reservations x
        WHERE x.period_key=b.period_key)<=lim.monthly_limit_microusd
      AND EXISTS (SELECT 1 FROM owner_kaggle_stage_receipts r WHERE r.plan_id=p.id
        AND r.owner_id=p.owner_id AND r.fingerprint=p.fingerprint
        AND r.dataset_binding_sha256=c.binding_sha256 AND json_valid(r.binding_json)
        AND json_extract(r.binding_json,'$.dataset_id')=c.dataset_id)
      AND EXISTS (SELECT 1 FROM provider_free_policies f WHERE f.provider='kaggle'
        AND f.max_cost_microusd=0 AND f.paid_fallback_allowed=0)`;
}
