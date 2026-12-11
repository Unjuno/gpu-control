// Durable, owner- and plan-bound fences. Not an MCP tool or provider transport.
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
      AND json_extract(plan_json, '$.provider')='kaggle'
      AND json_extract(plan_json, '$.execution_kind')='owner_selected_python'
      AND (? <> 'kaggle_kernel_push' OR EXISTS (SELECT 1 FROM owner_provider_operation_claims d
        WHERE d.plan_id=training_plans.id AND d.owner_id=training_plans.owner_id
          AND d.fingerprint=training_plans.fingerprint AND d.operation='kaggle_dataset_create' AND d.state='completed'
          AND d.dataset_id=? AND d.provider_version=?))
    ON CONFLICT(plan_id, operation) DO NOTHING RETURNING state`)
    .bind(operation, bindingSha256, datasetId, datasetVersion, now, now, descriptorJson, runId, owner, fingerprint, operation, datasetId, datasetVersion).first();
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

export async function advanceOwnerProviderOperation(db, identity, nextState, providerVersion = null) {
  validate(identity);
  const previous = nextState === 'sending' || nextState === 'preflight_blocked' ? 'claimed'
    : nextState === 'completed' ? 'sending' : null;
  if (!previous || (nextState === 'completed'
    ? !Number.isSafeInteger(providerVersion) || providerVersion < 1
    : providerVersion !== null)) throw new Error('OWNER_PROVIDER_TRANSITION_INVALID');
  const { owner, runId, fingerprint, operation, bindingSha256, datasetId, datasetVersion, now } = identity;
  return await db.prepare(`UPDATE owner_provider_operation_claims SET state=?, provider_version=?, updated_at=?
    WHERE plan_id=? AND owner_id=? AND fingerprint=? AND operation=? AND binding_sha256=? AND dataset_id=? AND dataset_version IS ? AND state=?
      AND (? <> 'sending' OR EXISTS (SELECT 1 FROM training_plans p
        WHERE p.id=owner_provider_operation_claims.plan_id AND p.owner_id=?
          AND p.fingerprint=? AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL
          AND p.dispatch_rejection IS NULL))
    RETURNING state, provider_version`)
    .bind(nextState, providerVersion, now, runId, owner, fingerprint, operation, bindingSha256, datasetId, datasetVersion, previous,
      nextState, owner, fingerprint).first();
}
