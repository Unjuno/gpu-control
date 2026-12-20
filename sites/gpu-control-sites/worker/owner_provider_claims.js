// Durable, owner- and plan-bound fences. Not an MCP tool or provider transport.
import { utcMonthKey } from './provider_budget_policy.js';
const HEX32 = /^[a-f0-9]{32}$/;
const HEX64 = /^[a-f0-9]{64}$/;
const OPERATIONS = new Set(["kaggle_dataset_create", "kaggle_kernel_push"]);

function validate({ owner, runId, fingerprint, operation, bindingSha256, datasetId, datasetVersion, now }) {
  if (typeof owner !== "string" || owner.length < 1 || owner.length > 256 ||
      !HEX32.test(runId) || !HEX64.test(fingerprint) || !OPERATIONS.has(operation) ||
      !HEX64.test(bindingSha256) || typeof datasetId !== 'string' ||
      !/^[A-Za-z0-9][A-Za-z0-9_-]{0,49}\/gc-source-[a-f0-9]{32}$/.test(datasetId) ||
      !datasetId.endsWith(`/gc-source-${runId}`) || !Number.isSafeInteger(now) || now < 0 ||
      (operation === 'kaggle_dataset_create' ? datasetVersion !== null :
        !Number.isSafeInteger(datasetVersion) || datasetVersion < 1)) {
    throw new Error("OWNER_PROVIDER_CLAIM_INVALID");
  }
}

export async function claimOwnerProviderOperation(db, identity, descriptorJson = null) {
  validate(identity);
  if (descriptorJson !== null && (typeof descriptorJson !== 'string' || descriptorJson.length > 2048)) {
    throw new Error('OWNER_PROVIDER_BINDING_INVALID');
  }
  const { owner, runId, fingerprint, operation, bindingSha256, datasetId, datasetVersion, now } = identity;
  const inserted = await db.prepare(`INSERT INTO owner_provider_operation_claims
    (plan_id, owner_id, fingerprint, operation, binding_sha256, dataset_id, dataset_version, state, created_at, updated_at, descriptor_json)
    SELECT id, owner_id, fingerprint, ?, ?, ?, ?, 'claimed', ?, ?, ? FROM training_plans
    WHERE id=? AND owner_id=? AND fingerprint=? AND dispatch_claimed_at IS NOT NULL
      AND dispatch_rejection IS NULL AND cancelled_at IS NULL AND cancel_requested_at IS NULL
      AND provider_result_json IS NULL AND cleanup_confirmed_at IS NULL
      AND json_extract(plan_json, '$.provider')='kaggle'
      AND json_extract(plan_json, '$.execution_kind')='owner_selected_python'
      AND json_type(plan_json, '$.provider_max_cost_microusd')='integer'
      AND json_extract(plan_json, '$.provider_max_cost_microusd')=0
      AND json_type(plan_json, '$.paid_fallback_allowed')='false'
      AND json_type(plan_json, '$.staging_max_cost_microusd')='integer'
      AND json_type(plan_json, '$.max_cost_microusd')='integer'
      AND json_extract(plan_json, '$.staging_max_cost_microusd')>0
      AND json_extract(plan_json, '$.staging_max_cost_microusd')=json_extract(plan_json, '$.max_cost_microusd')
      AND json_type(plan_json, '$.staging_runtime_seconds')='integer' AND json_extract(plan_json, '$.staging_runtime_seconds')=600
      AND json_type(plan_json, '$.staging_cpu_cores')='integer' AND json_extract(plan_json, '$.staging_cpu_cores')=1
      AND json_type(plan_json, '$.staging_memory_mib')='integer' AND json_extract(plan_json, '$.staging_memory_mib')=1024
      AND json_type(plan_json, '$.kernel_push_runtime_seconds')='integer' AND json_extract(plan_json, '$.kernel_push_runtime_seconds')=60
      AND json_type(plan_json, '$.dataset_upload_runtime_seconds')='integer'
      AND (json_extract(plan_json, '$.dataset_upload_runtime_seconds')=60 OR
        (json_extract(plan_json, '$.dataset_upload_runtime_seconds')=300 AND
         json_type(plan_json, '$.dataset_verification_runtime_seconds')='integer'))
      AND json_type(plan_json, '$.staging_hourly_microusd')='integer'
      AND json_extract(plan_json, '$.staging_hourly_microusd') BETWEEN 1 AND 1000000000
      AND json_type(plan_json, '$.estimated_total_sandbox_cost_microusd')='integer'
      AND (json_type(plan_json, '$.dataset_verification_runtime_seconds') IS NULL OR
        (json_type(plan_json, '$.dataset_verification_runtime_seconds')='integer' AND
         json_extract(plan_json, '$.dataset_verification_runtime_seconds') BETWEEN 30 AND 600))
      AND json_extract(plan_json, '$.estimated_total_sandbox_cost_microusd')=(json_extract(plan_json, '$.staging_hourly_microusd')*
        (660+json_extract(plan_json, '$.dataset_upload_runtime_seconds')+COALESCE(json_extract(plan_json, '$.dataset_verification_runtime_seconds'),0))+3239)/3240
      AND json_extract(plan_json, '$.estimated_total_sandbox_cost_microusd')<=json_extract(plan_json, '$.max_cost_microusd')
      AND EXISTS (SELECT 1 FROM provider_free_policies f WHERE f.provider='kaggle'
        AND f.max_cost_microusd=0 AND f.paid_fallback_allowed=0)
      AND EXISTS (SELECT 1 FROM modal_compute_budget_reservations b
        WHERE b.run_id=training_plans.id AND b.source='owner_selected_training'
          AND b.plan_fingerprint=training_plans.fingerprint
          AND b.reserved_microusd=json_extract(training_plans.plan_json, '$.staging_max_cost_microusd'))
      AND EXISTS (SELECT 1 FROM owner_kaggle_stage_receipts r
        WHERE r.plan_id=training_plans.id AND r.owner_id=training_plans.owner_id
          AND r.fingerprint=training_plans.fingerprint AND json_valid(r.binding_json)
          AND json_extract(r.binding_json, '$.dataset_id')=?
          AND json_extract(r.binding_json, '$.dataset_id')=json_extract(training_plans.plan_json, '$.kaggle_owner') || '/gc-source-' || training_plans.id
          AND (? <> 'kaggle_dataset_create' OR r.dataset_binding_sha256=?)
          AND (? <> 'kaggle_kernel_push' OR (json_valid(?)
            AND json_extract(r.binding_json, '$.kernel_id')=json_extract(training_plans.plan_json, '$.kaggle_owner') || '/gc-run-' || training_plans.id
            AND json_extract(?, '$.resource')=json_extract(r.binding_json, '$.kernel_id')
            AND json_extract(?, '$.runner_sha256')=json_extract(r.binding_json, '$.runner_sha256')
            AND json_extract(?, '$.dataset_id')=? AND json_extract(?, '$.dataset_version')=?)))
      AND (? <> 'kaggle_kernel_push' OR EXISTS (SELECT 1 FROM owner_provider_operation_claims d
        WHERE d.plan_id=training_plans.id AND d.owner_id=training_plans.owner_id
          AND d.fingerprint=training_plans.fingerprint AND d.operation='kaggle_dataset_create' AND d.state='completed'
          AND d.dataset_id=? AND d.provider_version=?))
    ON CONFLICT(plan_id, operation) DO NOTHING RETURNING state`)
    .bind(operation, bindingSha256, datasetId, datasetVersion, now, now, descriptorJson, runId, owner, fingerprint,
      datasetId, operation, bindingSha256, operation, descriptorJson, descriptorJson, descriptorJson,
      descriptorJson, datasetId, descriptorJson, datasetVersion, operation, datasetId, datasetVersion).first();
  if (inserted) return { created: true, state: 'claimed', provider_version: null };
  const existing = await getOwnerProviderOperation(db, identity);
  if (existing && descriptorJson !== null && existing.descriptor_json !== descriptorJson) {
    throw new Error('OWNER_PROVIDER_BINDING_INVALID');
  }
  return existing ? { created: false, ...existing } : null;
}

export async function getOwnerProviderOperation(db, identity) {
  validate(identity);
  const { owner, runId, fingerprint, operation, bindingSha256, datasetId, datasetVersion } = identity;
  return await db.prepare(`SELECT state, provider_version, descriptor_json FROM owner_provider_operation_claims
    WHERE plan_id=? AND owner_id=? AND fingerprint=? AND operation=? AND binding_sha256=? AND dataset_id=? AND dataset_version IS ?`)
    .bind(runId, owner, fingerprint, operation, bindingSha256, datasetId, datasetVersion).first();
}

export async function advanceOwnerProviderOperation(db, identity, nextState, providerVersion = null, { freshBudget = false } = {}) {
  validate(identity);
  const previous = nextState === 'sending' || nextState === 'preflight_blocked' ? 'claimed'
    : nextState === 'completed' ? 'sending' : null;
  if (typeof freshBudget !== 'boolean' || freshBudget && nextState !== 'sending' || !previous || (nextState === 'completed'
    ? !Number.isSafeInteger(providerVersion) || providerVersion < 1
    : providerVersion !== null)) throw new Error('OWNER_PROVIDER_TRANSITION_INVALID');
  const { owner, runId, fingerprint, operation, bindingSha256, datasetId, datasetVersion, now } = identity;
  return await db.prepare(`UPDATE owner_provider_operation_claims SET state=?, provider_version=?, updated_at=?
    WHERE plan_id=? AND owner_id=? AND fingerprint=? AND operation=? AND binding_sha256=? AND dataset_id=? AND dataset_version IS ? AND state=?
      AND (? <> 'sending' OR EXISTS (SELECT 1 FROM training_plans p
        WHERE p.id=owner_provider_operation_claims.plan_id AND p.owner_id=?
          AND p.fingerprint=? AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL
          AND p.dispatch_rejection IS NULL AND p.provider_result_json IS NULL AND p.cleanup_confirmed_at IS NULL AND json_valid(p.plan_json)
          AND json_extract(p.plan_json,'$.provider')='kaggle'
          AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
          AND json_type(p.plan_json,'$.paid_fallback_allowed')='false'
          AND json_type(p.plan_json,'$.provider_max_cost_microusd')='integer'
          AND json_extract(p.plan_json,'$.provider_max_cost_microusd')=0
          AND json_type(p.plan_json,'$.staging_max_cost_microusd')='integer'
          AND json_type(p.plan_json,'$.max_cost_microusd')='integer'
          AND json_extract(p.plan_json,'$.staging_max_cost_microusd')>0
          AND json_extract(p.plan_json,'$.staging_max_cost_microusd')=json_extract(p.plan_json,'$.max_cost_microusd')
          AND json_type(p.plan_json,'$.staging_runtime_seconds')='integer' AND json_extract(p.plan_json,'$.staging_runtime_seconds')=600
          AND json_type(p.plan_json,'$.staging_cpu_cores')='integer' AND json_extract(p.plan_json,'$.staging_cpu_cores')=1
          AND json_type(p.plan_json,'$.staging_memory_mib')='integer' AND json_extract(p.plan_json,'$.staging_memory_mib')=1024
          AND json_type(p.plan_json,'$.kernel_push_runtime_seconds')='integer' AND json_extract(p.plan_json,'$.kernel_push_runtime_seconds')=60
          AND json_type(p.plan_json,'$.dataset_upload_runtime_seconds')='integer'
          AND (json_extract(p.plan_json,'$.dataset_upload_runtime_seconds')=60 OR
            (json_extract(p.plan_json,'$.dataset_upload_runtime_seconds')=300 AND
             json_type(p.plan_json,'$.dataset_verification_runtime_seconds')='integer'))
          AND json_type(p.plan_json,'$.staging_hourly_microusd')='integer'
          AND json_extract(p.plan_json,'$.staging_hourly_microusd') BETWEEN 1 AND 1000000000
          AND json_type(p.plan_json,'$.estimated_total_sandbox_cost_microusd')='integer'
          AND (json_type(p.plan_json,'$.dataset_verification_runtime_seconds') IS NULL OR
            (json_type(p.plan_json,'$.dataset_verification_runtime_seconds')='integer' AND
             json_extract(p.plan_json,'$.dataset_verification_runtime_seconds') BETWEEN 30 AND 600))
          AND json_extract(p.plan_json,'$.estimated_total_sandbox_cost_microusd')=(json_extract(p.plan_json,'$.staging_hourly_microusd')*
            (660+json_extract(p.plan_json,'$.dataset_upload_runtime_seconds')+COALESCE(json_extract(p.plan_json,'$.dataset_verification_runtime_seconds'),0))+3239)/3240
          AND json_extract(p.plan_json,'$.estimated_total_sandbox_cost_microusd')<=json_extract(p.plan_json,'$.max_cost_microusd')
          AND EXISTS (SELECT 1 FROM provider_free_policies f WHERE f.provider='kaggle'
            AND f.max_cost_microusd=0 AND f.paid_fallback_allowed=0)
          AND (owner_provider_operation_claims.operation<>'kaggle_kernel_push' OR EXISTS (
            SELECT 1 FROM owner_provider_operation_claims d
            WHERE d.plan_id=p.id AND d.owner_id=p.owner_id AND d.fingerprint=p.fingerprint
              AND d.operation='kaggle_dataset_create' AND d.state='completed'
              AND d.dataset_id=owner_provider_operation_claims.dataset_id
              AND d.provider_version=owner_provider_operation_claims.dataset_version))
          AND EXISTS (SELECT 1 FROM modal_compute_budget_reservations b
            WHERE b.run_id=p.id AND b.source='owner_selected_training' AND b.plan_fingerprint=p.fingerprint
              AND b.reserved_microusd=json_extract(p.plan_json,'$.staging_max_cost_microusd'))
          AND EXISTS (SELECT 1 FROM owner_kaggle_stage_receipts r
            WHERE r.plan_id=p.id AND r.owner_id=p.owner_id AND r.fingerprint=p.fingerprint
              AND json_valid(r.binding_json) AND json_extract(r.binding_json,'$.dataset_id')=owner_provider_operation_claims.dataset_id
              AND json_extract(r.binding_json,'$.dataset_id')=json_extract(p.plan_json,'$.kaggle_owner') || '/gc-source-' || p.id
              AND (owner_provider_operation_claims.operation<>'kaggle_dataset_create'
                OR r.dataset_binding_sha256=owner_provider_operation_claims.binding_sha256)
              AND (owner_provider_operation_claims.operation<>'kaggle_kernel_push'
                OR (json_valid(owner_provider_operation_claims.descriptor_json)
                  AND json_extract(r.binding_json,'$.kernel_id')=json_extract(p.plan_json,'$.kaggle_owner') || '/gc-run-' || p.id
                  AND json_extract(owner_provider_operation_claims.descriptor_json,'$.resource')=json_extract(r.binding_json,'$.kernel_id')
                  AND json_extract(owner_provider_operation_claims.descriptor_json,'$.runner_sha256')=json_extract(r.binding_json,'$.runner_sha256')
                  AND json_extract(owner_provider_operation_claims.descriptor_json,'$.dataset_id')=owner_provider_operation_claims.dataset_id
                  AND json_extract(owner_provider_operation_claims.descriptor_json,'$.dataset_version')=owner_provider_operation_claims.dataset_version)))))
      ${freshBudget ? `AND EXISTS (SELECT 1 FROM training_plans q
        JOIN modal_compute_budget_reservations b ON b.run_id=q.id AND b.source='owner_selected_training'
          AND b.plan_fingerprint=q.fingerprint AND b.period_key=?
        JOIN modal_compute_budget_policy lim ON lim.scope='workspace'
        WHERE q.id=owner_provider_operation_claims.plan_id AND q.owner_id=owner_provider_operation_claims.owner_id
          AND q.fingerprint=owner_provider_operation_claims.fingerprint AND json_valid(q.plan_json)
          AND json_type(q.plan_json,'$.quote_expires_at')='integer' AND json_extract(q.plan_json,'$.quote_expires_at')>?
          AND b.reserved_microusd=json_extract(q.plan_json,'$.staging_max_cost_microusd')
          AND b.reserved_microusd<=lim.per_run_limit_microusd
          AND (SELECT COALESCE(SUM(x.reserved_microusd),0) FROM modal_compute_budget_reservations x
            WHERE x.period_key=b.period_key)<=lim.monthly_limit_microusd)` : ''}
    RETURNING state, provider_version`)
    .bind(nextState, providerVersion, now, runId, owner, fingerprint, operation, bindingSha256, datasetId, datasetVersion, previous,
      nextState, owner, fingerprint, ...(freshBudget ? [utcMonthKey(now),now] : [])).first();
}

// Written before the adapter request. A failed write leaves the existing
// one-shot claim fenced and MUST NOT be followed by Sandbox creation.
export async function recordOwnerKaggleSandboxIntent(db, identity) {
  validate(identity);
  const { owner, runId, fingerprint, operation, bindingSha256 } = identity;
  const result = await db.prepare(`INSERT INTO owner_kaggle_sandboxes
    (plan_id,owner_id,fingerprint,operation,binding_sha256)
    SELECT plan_id,owner_id,fingerprint,operation,binding_sha256 FROM owner_provider_operation_claims
    WHERE plan_id=? AND owner_id=? AND fingerprint=? AND operation=? AND binding_sha256=? AND state='sending'
    ON CONFLICT(plan_id,operation) DO NOTHING RETURNING plan_id`)
    .bind(runId,owner,fingerprint,operation,bindingSha256).first();
  return Boolean(result);
}

/** Record only an authenticated adapter tombstone bound to this exact claim.
 * This says nothing about prior source-stage resources or the run's budget. */
export async function recordOwnerKagglePrecreateBlock(db, identity, proof, now) {
  validate(identity);
  const { owner,runId,fingerprint,operation,bindingSha256,datasetId,datasetVersion }=identity;
  if (!Number.isSafeInteger(now) || now < 0 || !proof || typeof proof !== 'object' || Array.isArray(proof) ||
      Object.keys(proof).sort().join(',') !== 'binding_sha256,fingerprint,operation,owner,run_id,state' ||
      proof.state !== 'precreate_blocked' || proof.owner !== owner || proof.run_id !== runId ||
      proof.fingerprint !== fingerprint || proof.operation !== operation || proof.binding_sha256 !== bindingSha256)
    return false;
  const claim = db.prepare(`UPDATE owner_provider_operation_claims SET state='preflight_blocked',updated_at=?
    WHERE plan_id=? AND owner_id=? AND fingerprint=? AND operation=? AND binding_sha256=?
      AND dataset_id=? AND dataset_version IS ? AND state IN ('sending','preflight_blocked')
      AND EXISTS (SELECT 1 FROM owner_kaggle_sandboxes s WHERE s.plan_id=owner_provider_operation_claims.plan_id
        AND s.owner_id=? AND s.fingerprint=? AND s.operation=? AND s.binding_sha256=?
        AND s.sandbox_id IS NULL AND s.stopped_at IS NULL)`)
    .bind(now,runId,owner,fingerprint,operation,bindingSha256,datasetId,datasetVersion,
      owner,fingerprint,operation,bindingSha256);
  const sandbox = db.prepare(`UPDATE owner_kaggle_sandboxes SET not_created_at=COALESCE(not_created_at,?)
    WHERE plan_id=? AND owner_id=? AND fingerprint=? AND operation=? AND binding_sha256=?
      AND sandbox_id IS NULL AND stopped_at IS NULL AND EXISTS (SELECT 1 FROM owner_provider_operation_claims c
        WHERE c.plan_id=owner_kaggle_sandboxes.plan_id AND c.owner_id=? AND c.fingerprint=?
          AND c.operation=? AND c.binding_sha256=? AND c.state='preflight_blocked')`)
    .bind(now,runId,owner,fingerprint,operation,bindingSha256,owner,fingerprint,operation,bindingSha256);
  const results=await db.batch([claim,sandbox]);
  return results?.[0]?.meta?.changes === 1 && results?.[1]?.meta?.changes === 1;
}

export async function recordOwnerKaggleSandboxObservation(db, identity, sandboxId, stopped, now, observed=null) {
  validate(identity);
  if (typeof sandboxId !== 'string' || !/^sb-[A-Za-z0-9]{8,128}$/.test(sandboxId) ||
      typeof stopped !== 'boolean' || !Number.isSafeInteger(now) || now < 0) throw new Error('SANDBOX_OBSERVATION_INVALID');
  const { owner,runId,fingerprint,operation,bindingSha256 }=identity;
  const diagnostic = stopped && operation==='kaggle_kernel_push' ? senderDiagnostic(observed) : null;
  const fields = diagnostic ? ', sender_http_status=CASE WHEN sender_stage IS NULL THEN ? ELSE sender_http_status END, sender_stage=COALESCE(sender_stage,?)' : '';
  const result=await db.prepare(`UPDATE owner_kaggle_sandboxes SET sandbox_id=COALESCE(sandbox_id,?),
      stopped_at=CASE WHEN ? THEN COALESCE(stopped_at,?) ELSE stopped_at END${fields}
    WHERE plan_id=? AND owner_id=? AND fingerprint=? AND operation=? AND binding_sha256=?
      AND not_created_at IS NULL AND (sandbox_id IS NULL OR sandbox_id=?) AND (stopped_at IS NULL OR ?=1)
    RETURNING sandbox_id,stopped_at`).bind(sandboxId,stopped ? 1 : 0,now,
      ...(diagnostic ? [diagnostic.http_status??null,diagnostic.sender_stage] : []),runId,owner,fingerprint,operation,
      bindingSha256,sandboxId,stopped ? 1 : 0).first();
  return Boolean(result);
}

export function senderDiagnostic(value) {
  if (!['validate','identity','list','construct','sending','responded','dataset_rejected',
        'metadata_rejected','provider_error','response_unverified','version_reported'].includes(value?.sender_stage)) return null;
  return {sender_stage:value.sender_stage,...([400,401,403,404,409,429].includes(value.http_status)
    ? {http_status:value.http_status} : {})};
}

export async function readKernelSenderDiagnostic(db,owner,runId,fingerprint) {
  const row=await db.prepare(`SELECT s.sender_stage,s.sender_http_status AS http_status
    FROM owner_kaggle_sandboxes s JOIN owner_provider_operation_claims c
      ON c.plan_id=s.plan_id AND c.owner_id=s.owner_id AND c.fingerprint=s.fingerprint
      AND c.operation=s.operation AND c.binding_sha256=s.binding_sha256
    WHERE s.plan_id=? AND s.owner_id=? AND s.fingerprint=? AND s.operation='kaggle_kernel_push'
      AND s.stopped_at IS NOT NULL AND s.sandbox_id IS NOT NULL AND s.not_created_at IS NULL`)
    .bind(runId,owner,fingerprint).first();
  return senderDiagnostic(row);
}
