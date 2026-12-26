import { isolatedKaggleLease } from './kaggle_isolation.js';
import { HF_CONTROL_RESERVE } from './owner_hf_funding.js';
import { prepareModalComputeBudgetReservation, utcMonthKey } from "./provider_budget_policy.js";
import { MAP_TRAINING_MAX_MONTHLY_MICROUSD } from "./training_policy.js";

// The persisted chatgpt_mcp_write_confirmation enum is a legacy schema value
// shared by all authenticated MCP clients. Authorization must already be
// established. This single write reserves the whole plan ceiling and prevents
// concurrent or duplicate dispatch claims.
export async function claimTrainingDispatch(db, owner, runId, fingerprint, now, monthlyLimit, authorization,
  maxMonthlyLimit = MAP_TRAINING_MAX_MONTHLY_MICROUSD, modalReservation = null) {
  if (!Number.isSafeInteger(now) || now < 0 || !Number.isSafeInteger(monthlyLimit) || monthlyLimit < 1 ||
      !Number.isSafeInteger(maxMonthlyLimit) || maxMonthlyLimit < 1 || monthlyLimit > maxMonthlyLimit) {
    throw new Error("TRAINING_BUDGET_NOT_CONFIGURED");
  }
  if (!authorization || !["site_owner_plan_confirmation", "chatgpt_mcp_write_confirmation"]
      .includes(authorization.authorization_source) ||
      authorization.authorized_by !== owner || authorization.decision_record_id !== `training-plan:${runId}:${fingerprint}` ||
      !/^[0-9a-f]{40}$/.test(authorization.control_plane_sha || "") ||
      !/^[0-9a-f]{32}$/.test(authorization.authorization_id || "") ||
      !/^[0-9a-f]{64}$/.test(authorization.authorization_reference || "")) {
    throw new Error("TRAINING_AUTHORIZATION_INVALID");
  }
  const date = new Date(now * 1000);
  const monthStart = Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), 1) / 1000;
  const periodKey = utcMonthKey(now);
  const kaggleStage = modalReservation?.kind === "owner_kaggle_stage";
  const runpodStage = modalReservation?.kind === "owner_runpod_stage";
  const hfEvaluation = modalReservation?.kind === "owner_hf_evaluation";
  const cpuStage = kaggleStage || runpodStage;
  if ((modalReservation?.kind !== undefined && !cpuStage && !hfEvaluation) ||
      ((cpuStage || hfEvaluation) && modalReservation.source !== "owner_selected_training")) {
    throw new Error("TRAINING_BUDGET_NOT_CONFIGURED");
  }
  const fundedHf = hfEvaluation && modalReservation.controlReservationMicrousd !== undefined;
  if (fundedHf && modalReservation.controlReservationMicrousd!==HF_CONTROL_RESERVE)
    throw new Error('TRAINING_BUDGET_NOT_CONFIGURED');
  const budgetReservation = modalReservation && (!hfEvaluation || fundedHf) ? {
    runId, source: modalReservation.source, fingerprint, periodKey,
    requestedMicrousd: fundedHf ? modalReservation.controlReservationMicrousd : modalReservation.requestedMicrousd,
    now, requireGpuAdmission: !cpuStage && !hfEvaluation,
  } : null;
  const budgetInsert = budgetReservation ? prepareModalComputeBudgetReservation(db, budgetReservation) : null;
  const modalBudgetClaimGate = hfEvaluation ? `
      AND json_extract(plan_json,'$.provider')='huggingface_space'
      AND json_extract(plan_json,'$.execution_kind')='owner_selected_python'
      AND json_extract(plan_json,'$.manifest.task')='evaluate'
      AND json_extract(plan_json,'$.accelerator')='ZeroGPU'
      AND json_type(plan_json,'$.runtime_seconds')='integer'
      AND json_extract(plan_json,'$.runtime_seconds') BETWEEN 1 AND 60
      AND json_type(plan_json,'$.paid_fallback_allowed')='false'
      AND json_type(plan_json,'$.max_cost_microusd')='integer'
      AND json_extract(plan_json,'$.max_cost_microusd')=0
      AND json_type(plan_json,'$.provider_max_cost_microusd')='integer'
      AND json_extract(plan_json,'$.provider_max_cost_microusd')=0
      ${fundedHf ? `AND json_extract(plan_json,'$.staging_and_control_cost')='included_modal_credit'
        AND json_type(plan_json,'$.additional_charge_cap_microusd')='integer'
        AND json_extract(plan_json,'$.additional_charge_cap_microusd')=0
        AND json_type(plan_json,'$.control_reservation_microusd')='integer'
        AND EXISTS (SELECT 1 FROM modal_compute_budget_reservations r
          WHERE r.run_id=? AND r.source=? AND r.plan_fingerprint=? AND r.period_key=? AND r.reserved_microusd=?
            AND r.reserved_microusd=json_extract(training_plans.plan_json,'$.control_reservation_microusd'))`
        : "AND json_type(plan_json,'$.control_reservation_microusd') IS NULL"}
      AND EXISTS (SELECT 1 FROM provider_free_policies f WHERE f.provider='huggingface_space'
        AND f.max_cost_microusd=0 AND f.paid_fallback_allowed=0)` : budgetReservation ? `
      ${kaggleStage ? `AND json_extract(plan_json, '$.provider')='kaggle'
        AND json_extract(plan_json, '$.execution_kind')='owner_selected_python'
        AND json_type(plan_json, '$.provider_max_cost_microusd')='integer'
        AND json_extract(plan_json, '$.provider_max_cost_microusd')=0
        AND json_type(plan_json, '$.paid_fallback_allowed')='false'
        AND json_extract(plan_json, '$.paid_fallback_allowed')=0
        AND EXISTS (SELECT 1 FROM provider_free_policies f WHERE f.provider='kaggle'
          AND f.max_cost_microusd=0 AND f.paid_fallback_allowed=0)
        AND json_type(plan_json, '$.staging_max_cost_microusd')='integer'
        AND json_type(plan_json, '$.max_cost_microusd')='integer'
        AND json_extract(plan_json, '$.staging_max_cost_microusd')=json_extract(plan_json, '$.max_cost_microusd')`
        : runpodStage ? `AND json_extract(plan_json, '$.provider')='runpod_gpu'
        AND json_extract(plan_json, '$.execution_kind')='owner_selected_python'
        AND json_type(plan_json, '$.paid')='true' AND json_type(plan_json, '$.paid_fallback_allowed')='false'
        AND json_type(plan_json,'$.release_bound')='true'
        AND json_type(plan_json,'$.provider_charge_hard_capped')='true'
        AND json_extract(plan_json,'$.funding.automatic_retries')=0
        AND json_type(plan_json,'$.funding.expires_at')='integer' AND json_extract(plan_json,'$.funding.expires_at')>?
        AND length(json_extract(plan_json,'$.funding.evidence_sha256'))=64
        AND json_extract(plan_json,'$.funding.evidence_sha256') NOT GLOB '*[^0-9a-f]*'
        AND json_extract(plan_json,'$.funding.staging_microusd')=json_extract(plan_json,'$.estimated_staging_cost_microusd')
        AND json_extract(plan_json,'$.funding.maximum_total_microusd') BETWEEN
          json_extract(plan_json,'$.estimated_total_compute_microusd') AND json_extract(plan_json,'$.max_cost_microusd')
        AND NOT EXISTS (SELECT 1 FROM training_plans used WHERE used.dispatch_claimed_at IS NOT NULL
          AND json_extract(used.plan_json,'$.funding.evidence_sha256')=json_extract(training_plans.plan_json,'$.funding.evidence_sha256'))
        AND json_type(plan_json, '$.estimated_staging_cost_microusd')='integer'
        AND json_extract(plan_json, '$.estimated_staging_cost_microusd')>0
        AND json_type(plan_json, '$.staging_hourly_microusd')='integer'
        AND json_extract(plan_json, '$.staging_hourly_microusd') BETWEEN 1 AND 1000000000
        AND json_type(plan_json, '$.staging_max_seconds')='integer'
        AND json_extract(plan_json, '$.staging_max_seconds')=1800
        AND json_extract(plan_json, '$.estimated_staging_cost_microusd')=
          (json_extract(plan_json, '$.staging_hourly_microusd')*1800+3239)/3240
        AND json_type(plan_json, '$.staging_quote_expires_at')='integer'
        AND json_extract(plan_json, '$.staging_quote_expires_at')>?
        AND json_type(plan_json, '$.quote_expires_at')='integer' AND json_extract(plan_json, '$.quote_expires_at')>?
        AND json_type(plan_json, '$.estimated_provider_cost_microusd')='integer'
        AND json_extract(plan_json, '$.estimated_provider_cost_microusd')>0
        AND json_type(plan_json, '$.estimated_total_compute_microusd')='integer'
        AND json_extract(plan_json, '$.estimated_total_compute_microusd')=
          json_extract(plan_json, '$.estimated_provider_cost_microusd')+json_extract(plan_json, '$.estimated_staging_cost_microusd')
        AND json_type(plan_json, '$.max_cost_microusd')='integer'
        AND json_extract(plan_json, '$.max_cost_microusd') BETWEEN 1 AND 1000000
        AND json_extract(plan_json, '$.estimated_total_compute_microusd')<=json_extract(plan_json, '$.max_cost_microusd')
        AND NOT EXISTS (SELECT 1 FROM training_plans q WHERE q.dispatch_claimed_at>=? AND NOT json_valid(q.plan_json))
        AND EXISTS (SELECT 1 FROM provider_budget_policies b WHERE b.provider='runpod_gpu'
          AND json_extract(plan_json, '$.max_cost_microusd')<=b.per_run_limit_microusd
          AND (b.monthly_limit_microusd IS NULL OR json_extract(plan_json, '$.max_cost_microusd')+
            COALESCE((SELECT SUM(r.reserved_microusd) FROM provider_budget_reservations r
              WHERE r.provider='runpod_gpu' AND r.period_key=?),0)+
            COALESCE((SELECT SUM(json_extract(q.plan_json, '$.max_cost_microusd')) FROM training_plans q
              WHERE q.dispatch_claimed_at>=? AND json_extract(q.plan_json, '$.provider')='runpod_gpu'),0)
            <=b.monthly_limit_microusd))`
        : `AND EXISTS (SELECT 1 FROM modal_gpu_admission_policy b
          WHERE b.scope='workspace' AND b.admission_enabled=1)`}
      AND EXISTS (SELECT 1 FROM modal_compute_budget_reservations r
        WHERE r.run_id=? AND r.source=? AND r.plan_fingerprint=? AND r.period_key=? AND r.reserved_microusd=?
          ${kaggleStage ? "AND r.reserved_microusd=json_extract(training_plans.plan_json, '$.staging_max_cost_microusd')" :
            runpodStage ? "AND r.reserved_microusd=json_extract(training_plans.plan_json, '$.estimated_staging_cost_microusd')" : ""})` : "";
  const isolation=isolatedKaggleLease(modalReservation,runId,now);
  const claimStatement = db.prepare(`UPDATE training_plans SET dispatch_claimed_at=?
    WHERE owner_id=? AND id=? AND fingerprint=?
      AND cancelled_at IS NULL AND cancel_requested_at IS NULL AND dispatch_claimed_at IS NULL AND expires_at>?
      AND NOT EXISTS (SELECT 1 FROM training_plans p WHERE p.owner_id=training_plans.owner_id
        AND p.id<>training_plans.id AND ${holdsTrainingLease(now, modalReservation)} ${isolation.sql})
      AND EXISTS (SELECT 1 FROM training_authorizations a WHERE a.plan_id=training_plans.id
        AND a.owner_id=training_plans.owner_id AND a.fingerprint=training_plans.fingerprint
        AND a.authorization_id=? AND a.authorization_reference=? AND a.control_plane_sha=?
        AND a.authorization_source IN ('site_owner_plan_confirmation','chatgpt_mcp_write_confirmation') AND a.authorized_by=?
        AND a.decision_record_id=? AND a.authorized_at IS NOT NULL
        AND a.consumed_at IS NULL AND a.expires_at>?)
      ${modalBudgetClaimGate}
      ${runpodStage || hfEvaluation ? '' : `AND json_extract(plan_json, '$.max_cost_microusd') +
        COALESCE((SELECT SUM(json_extract(p.plan_json, '$.max_cost_microusd'))
          FROM training_plans p WHERE p.dispatch_claimed_at>=?), 0) <= ?`}
    RETURNING plan_json`).bind(now, owner, runId, fingerprint, now, ...isolation.args, authorization.authorization_id,
      authorization.authorization_reference, authorization.control_plane_sha, owner,
      authorization.decision_record_id, now,
      ...(runpodStage ? [now, now, now, monthStart, periodKey, monthStart] : []),
      ...(budgetReservation ? [runId, budgetReservation.source, fingerprint, periodKey,
        budgetReservation.requestedMicrousd] : []), ...(runpodStage || hfEvaluation ? [] : [monthStart, monthlyLimit]));
  const authorizationStatement = db.prepare(`UPDATE training_authorizations SET consumed_at=?
      WHERE plan_id=? AND owner_id=? AND fingerprint=? AND control_plane_sha=?
        AND authorization_id=? AND authorization_reference=?
        AND authorization_source IN ('site_owner_plan_confirmation','chatgpt_mcp_write_confirmation') AND authorized_by=?
        AND decision_record_id=? AND authorized_at IS NOT NULL AND expires_at>?
        AND consumed_at IS NULL AND EXISTS (SELECT 1 FROM training_plans p
          WHERE p.id=training_authorizations.plan_id AND p.owner_id=training_authorizations.owner_id
            AND p.fingerprint=training_authorizations.fingerprint AND p.dispatch_claimed_at=?)`)
      .bind(now, runId, owner, fingerprint, authorization.control_plane_sha,
        authorization.authorization_id, authorization.authorization_reference, owner,
        authorization.decision_record_id, now, now);
  const cleanupReservation = budgetReservation ? db.prepare(`DELETE FROM modal_compute_budget_reservations
    WHERE run_id=? AND source=? AND plan_fingerprint=? AND period_key=? AND reserved_microusd=?
      AND NOT EXISTS (SELECT 1 FROM training_plans p WHERE p.id=?
        AND (p.owner_id<>? OR p.fingerprint<>? OR p.dispatch_claimed_at IS NOT NULL))`)
    .bind(runId, budgetReservation.source, fingerprint, periodKey,
      budgetReservation.requestedMicrousd, runId, owner, fingerprint) : null;
  const statements = budgetInsert
    ? [budgetInsert, claimStatement, authorizationStatement, cleanupReservation]
    : [claimStatement, authorizationStatement];
  const claimIndex = budgetInsert ? 1 : 0;
  const results = await db.batch(statements);
  return results?.[claimIndex]?.results?.[0] || null;
}


// Keep recovery hints aligned with the atomic claim. No read grants admission.
function holdsTrainingLease(now, modalReservation) {
  if (!Number.isSafeInteger(now) || now < 0) throw new Error("INVALID_ARGUMENTS");
  const kaggleStage = modalReservation?.kind === "owner_kaggle_stage";
  const cpuStage = kaggleStage || modalReservation?.kind === "owner_runpod_stage" ||
    modalReservation?.kind === 'owner_hf_evaluation';
  // This immutable, owner-bound fence covers one reviewed cancelled CPU
  // staging attempt. Its cleanup and budget remain unresolved and reserved.
  // Every other unclean run retains the normal owner-wide lease.
  const allowCancelledStage = modalReservation?.source === "owner_selected_training" &&
    ((!cpuStage && modalReservation?.legacyFenceReady === true) ||
      (cpuStage && modalReservation?.cpuLegacyGpuFenceVerified === true));
  const cancelledStageGate = allowCancelledStage ? `AND NOT EXISTS (
    SELECT 1 FROM training_cancelled_stage_admissions f
    WHERE f.owner_id=p.owner_id AND f.run_id=p.id AND f.fingerprint=p.fingerprint
      AND f.run_id='a99f535884854069b39b332e32290c0b'
      AND f.fingerprint='4bdf46d267e062c8020da4dccb048de9b0c30fc98a1d864ea9f4a63beeca10a4'
      AND f.observed_at BETWEEN p.dispatch_claimed_at AND p.dispatch_claimed_at+3600
      AND p.cancel_requested_at IS NOT NULL AND p.cancel_requested_at<=f.observed_at
      AND p.provider_result_json IS NULL)` : "";
  // Only an identified stopped source stage and a fenced no-create sender can
  // stop holding the active-run lease. A completed dataset is allowed only if
  // its sender has stopped and the kernel sender is either fenced before
  // creation or stopped with a fresh authenticated terminal provider read.
  // Cost reservation, retained volumes/datasets and cleanup remain unchanged.
  const stoppedKaggleGate = modalReservation?.kaggleStoppedFenceReady === true ? `AND NOT EXISTS (
    SELECT 1 FROM owner_kaggle_stage_stops s
    WHERE s.plan_id=p.id AND s.owner_id=p.owner_id AND s.fingerprint=p.fingerprint
      AND s.source_commit=json_extract(p.plan_json,'$.commit') AND s.observed_at>=p.dispatch_claimed_at
      AND json_extract(p.plan_json,'$.provider')='kaggle'
      AND EXISTS (SELECT 1 FROM owner_provider_operation_claims c
        JOIN owner_kaggle_sandboxes k ON k.plan_id=c.plan_id AND k.operation=c.operation
          AND k.owner_id=c.owner_id AND k.fingerprint=c.fingerprint AND k.binding_sha256=c.binding_sha256
        WHERE c.plan_id=s.plan_id AND c.owner_id=s.owner_id AND c.fingerprint=s.fingerprint
          AND c.operation='kaggle_dataset_create'
          AND (json_type(p.plan_json,'$.dataset_verification_runtime_seconds') IS NULL OR
            (c.state='preflight_blocked' AND NOT EXISTS (SELECT 1 FROM owner_kaggle_dataset_verifications v WHERE v.plan_id=p.id)) OR
            EXISTS (SELECT 1 FROM owner_kaggle_dataset_verifications v
              WHERE v.plan_id=c.plan_id AND v.owner_id=c.owner_id AND v.fingerprint=c.fingerprint
                AND v.binding_sha256=c.binding_sha256 AND v.dataset_id=c.dataset_id AND v.dataset_version=1
                AND v.state='verified' AND v.sandbox_id IS NOT NULL AND v.sandbox_stopped_at IS NOT NULL
                AND v.verified_at IS NOT NULL AND v.not_created_at IS NULL)) AND (
            (c.state='preflight_blocked' AND k.sandbox_id IS NULL AND k.stopped_at IS NULL
              AND k.not_created_at IS NOT NULL AND NOT EXISTS (SELECT 1 FROM owner_provider_operation_claims g
                WHERE g.plan_id=p.id AND g.operation='kaggle_kernel_push'))
            OR (c.state='completed' AND c.provider_version=1 AND k.sandbox_id IS NOT NULL
              AND k.stopped_at IS NOT NULL AND k.not_created_at IS NULL AND EXISTS (
                SELECT 1 FROM owner_provider_operation_claims g JOIN owner_kaggle_sandboxes t
                  ON t.plan_id=g.plan_id AND t.owner_id=g.owner_id AND t.fingerprint=g.fingerprint
                    AND t.operation=g.operation AND t.binding_sha256=g.binding_sha256
                WHERE g.plan_id=c.plan_id AND g.owner_id=c.owner_id AND g.fingerprint=c.fingerprint
                  AND g.operation='kaggle_kernel_push' AND g.dataset_id=c.dataset_id
                  AND g.dataset_version=c.provider_version AND (
                    (g.state='preflight_blocked' AND t.sandbox_id IS NULL AND t.stopped_at IS NULL AND t.not_created_at IS NOT NULL)
                    OR (g.state='completed' AND g.provider_version=1 AND t.sandbox_id IS NOT NULL
                      AND t.stopped_at IS NOT NULL AND t.not_created_at IS NULL AND EXISTS (
                        SELECT 1 FROM owner_kaggle_kernel_observations h
                        WHERE h.plan_id=g.plan_id AND h.owner_id=g.owner_id AND h.fingerprint=g.fingerprint
                          AND h.binding_sha256=g.binding_sha256 AND h.provider_version=g.provider_version
                          AND h.provider_state IN ('complete','error','cancelled')
                          AND h.observed_at BETWEEN ${now - 60} AND ${now}))))))))` : "";
  return `p.dispatch_claimed_at IS NOT NULL AND p.dispatch_rejection IS NULL
    AND p.cleanup_confirmed_at IS NULL ${cancelledStageGate} ${stoppedKaggleGate}`;
}

export async function findTrainingLeaseHolder(db, owner, runId, now, reservation) {
  const isolation=isolatedKaggleLease(reservation,runId,now);
  return db.prepare(`SELECT p.id FROM training_plans p WHERE p.owner_id=? AND p.id<>?
    AND ${holdsTrainingLease(now, reservation)} ${isolation.sql}
    ORDER BY p.dispatch_claimed_at,p.id LIMIT 1`).bind(owner, runId,...isolation.args).first();
}

// External GPU providers stage on Modal CPU. Require the authenticated
// adapter's live GPU-start fence as well as the exact D1 check in the claim.
export async function cpuStageLeaseEvidence(env,owner,delegate) {
  let verified = false;
  try {
    const pending = await env.DB.prepare(`SELECT id FROM training_plans
      WHERE owner_id=? AND id='a99f535884854069b39b332e32290c0b'
        AND cancel_requested_at IS NOT NULL AND cleanup_confirmed_at IS NULL
        AND dispatch_claimed_at IS NOT NULL AND dispatch_rejection IS NULL`).bind(owner).first();
    if (pending) {
      const caps = await delegate(env, owner, 'experiment_capabilities', {});
      verified =
        caps?.status === 'ok' && caps.machine_state?.owner_selected_training?.legacy_cancel_gpu_fence_v1 === true;
    }
  } catch { /* Without proof the normal exclusive lease applies. */ }
  return {cpuLegacyGpuFenceVerified:verified,
    kaggleStoppedFenceReady:env.OWNER_KAGGLE_STOPPED_FENCE_ENABLED==='true'};
}
