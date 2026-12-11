// Internal orchestration only. Callers must authenticate the owner, create and
// validate the exact immutable plan/binding, and verify quota before dispatch.
import { advanceOwnerProviderOperation, claimOwnerProviderOperation, getOwnerProviderOperation, recordOwnerKagglePrecreateBlock } from './owner_provider_claims.js';
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';

const HEX64 = /^[a-f0-9]{64}$/;
const ACCOUNT = /^[A-Za-z0-9][A-Za-z0-9_-]{0,49}$/;
const isHash = (value) => typeof value === 'string' && HEX64.test(value);

// The descriptor must be built from the authenticated stored plan and verified
// stage, never from a client-provided resource URL or a provider log.
export async function ownerProviderBindingDigest(identity, descriptor) {
  if (!identity || typeof identity.owner !== 'string' || !/^[a-f0-9]{32}$/.test(identity.runId || '') ||
      !isHash(identity.fingerprint) || !descriptor || typeof descriptor !== 'object' || Array.isArray(descriptor)) {
    throw new Error('OWNER_PROVIDER_BINDING_INVALID');
  }
  const kernel = identity.operation === 'kaggle_kernel_push';
  const keys = kernel ? ['dataset_id', 'dataset_version', 'resource', 'runner_sha256']
    : ['resource', 'source_sha256', 'wheelhouse_sha256'];
  if (!['kaggle_dataset_create', 'kaggle_kernel_push'].includes(identity.operation) ||
      Object.keys(descriptor).sort().join(',') !== keys.join(',') ||
      typeof descriptor.resource !== 'string') throw new Error('OWNER_PROVIDER_BINDING_INVALID');
  const parts = descriptor.resource.split('/');
  const expectedSlug = `${kernel ? 'gc-run-' : 'gc-source-'}${identity.runId}`;
  if (parts.length !== 2 || !ACCOUNT.test(parts[0]) || parts[1] !== expectedSlug ||
      (kernel ? descriptor.dataset_id !== identity.datasetId || descriptor.dataset_id !== `${parts[0]}/gc-source-${identity.runId}` ||
        descriptor.dataset_version !== identity.datasetVersion || !Number.isSafeInteger(descriptor.dataset_version) ||
        descriptor.dataset_version < 1 || !isHash(descriptor.runner_sha256)
        : descriptor.resource !== identity.datasetId || identity.datasetVersion !== null || !isHash(descriptor.source_sha256) ||
          !isHash(descriptor.wheelhouse_sha256))) throw new Error('OWNER_PROVIDER_BINDING_INVALID');
  return sha256Hex(canonicalJson({ owner: identity.owner, run_id: identity.runId,
    fingerprint: identity.fingerprint, operation: identity.operation,
    dataset_version: identity.datasetVersion, descriptor }));
}

async function boundResource(identity, descriptor) {
  if (await ownerProviderBindingDigest(identity, descriptor) !== identity.bindingSha256) {
    throw new Error('OWNER_PROVIDER_BINDING_INVALID');
  }
  return descriptor.resource;
}

function validObservation(identity, descriptor, response) {
  if (!response || typeof response !== 'object' || typeof descriptor.resource !== 'string' ||
      response.binding_verified !== true) return false;
  if (identity.operation === 'kaggle_dataset_create') {
    return response.state === 'verified' && response.dataset_id === descriptor.resource &&
      response.private === true && response.status === 'ready' &&
      response.source_sha256 === descriptor.source_sha256 && response.wheelhouse_sha256 === descriptor.wheelhouse_sha256 &&
      Number.isSafeInteger(response.version) && response.version >= 1;
  }
  // completed here means the kernel identity was recovered. Kaggle's pulled
  // metadata supplies a dataset slug but does not prove its mounted version.
  // The fixed runner checks source/lock/wheel hashes before running user code.
  return response.state === 'submitted' && response.kernel_id === descriptor.resource &&
    response.dataset_id === descriptor.dataset_id && response.runner_sha256 === descriptor.runner_sha256 &&
    response.private === true && response.version === 1;
}

function visibleState(state) {
  if (state === 'claimed' || state === 'sending') return 'uncertain';
  return state === 'preflight_blocked' ? 'blocked' : state;
}

/** Reserve a send exactly once. An unknown outcome never triggers another send. */
export async function dispatchOwnerProviderOperation(db, identity, descriptor, delegate, {freshBudget = false} = {}) {
  await boundResource(identity, descriptor);
  const claim = await claimOwnerProviderOperation(db, identity, canonicalJson(descriptor));
  if (!claim) return { state: 'blocked' };
  if (!claim.created && claim.state !== 'claimed') return { state: visibleState(claim.state),
    ...(claim.provider_version !== null ? { version: claim.provider_version } : {}) };
  // Only a claim that has never entered sending may resume. Recheck current
  // month, workspace limits and quote atomically with that one-shot transition.
  const fence = await advanceOwnerProviderOperation(db, identity, 'sending', null, {freshBudget:freshBudget || !claim.created});
  if (!fence) return { state: 'blocked' };
  let response;
  try { response = await delegate(); } catch { return { state: 'uncertain' }; }
  if (response?.state === 'precreate_blocked') {
    try {
      if (await recordOwnerKagglePrecreateBlock(db,identity,response,identity.now))
        return {state:'blocked',reason:'SENDER_NOT_CREATED'};
    } catch { /* A failed durable write remains uncertain. */ }
    return {state:'uncertain'};
  }
  // Even a worker-not-deployed rejection is not proof that no other
  // adapter revision or in-flight request started work. Once 'sending' is
  // durable, only verified readback may complete it; never release or resend.
  if (!validObservation(identity, descriptor, response)) return { state: 'uncertain' };
  const saved = await advanceOwnerProviderOperation(db, identity, 'completed', response.version);
  return saved ? { state: 'completed', version: response.version } : { state: 'uncertain' };
}

/** Recover only the immutable, owner-scoped descriptor; this never sends. */
export async function restoreOwnerProviderOperation(db, owner, runId, fingerprint, operation, now) {
  if (typeof owner !== 'string' || owner.length < 1 || owner.length > 256 ||
      typeof runId !== 'string' || !/^[a-f0-9]{32}$/.test(runId) || !isHash(fingerprint) ||
      !['kaggle_dataset_create', 'kaggle_kernel_push'].includes(operation) ||
      !Number.isSafeInteger(now) || now < 0) throw new Error('OWNER_PROVIDER_BINDING_INVALID');
  const row = await db.prepare(`SELECT c.binding_sha256, c.dataset_id, c.dataset_version,
      c.descriptor_json, c.state, c.provider_version FROM owner_provider_operation_claims c
    JOIN training_plans p ON p.id=c.plan_id AND p.owner_id=c.owner_id AND p.fingerprint=c.fingerprint
    WHERE c.owner_id=? AND c.plan_id=? AND c.fingerprint=? AND c.operation=?
      AND p.dispatch_claimed_at IS NOT NULL AND json_extract(p.plan_json, '$.provider')='kaggle'
      AND json_extract(p.plan_json, '$.execution_kind')='owner_selected_python'`)
    .bind(owner, runId, fingerprint, operation).first();
  if (!row || row.descriptor_json === null) return null;
  let descriptor;
  try {
    if (typeof row.descriptor_json !== 'string' || row.descriptor_json.length > 2048) throw new Error();
    descriptor = JSON.parse(row.descriptor_json);
    if (canonicalJson(descriptor) !== row.descriptor_json) throw new Error();
  } catch { throw new Error('OWNER_PROVIDER_BINDING_INVALID'); }
  const identity = { owner, runId, fingerprint, operation, now, bindingSha256: row.binding_sha256,
    datasetId: row.dataset_id, datasetVersion: row.dataset_version };
  // Validate both the claim identity and its canonical descriptor digest.
  if (!await getOwnerProviderOperation(db, identity)) throw new Error('OWNER_PROVIDER_BINDING_INVALID');
  await boundResource(identity, descriptor);
  return { identity, descriptor, state: row.state, provider_version: row.provider_version };
}

/** Recover a sending claim using read-only provider evidence, never another push. */
export async function reconcileOwnerProviderOperation(db, identity, descriptor, observe) {
  await boundResource(identity, descriptor);
  const claim = await getOwnerProviderOperation(db, identity);
  if (!claim) return { state: 'blocked' };
  if (claim.state !== 'sending') return { state: visibleState(claim.state),
    ...(claim.provider_version !== null ? { version: claim.provider_version } : {}) };
  let response;
  try { response = await observe(); } catch { return { state: 'uncertain' }; }
  if (!validObservation(identity, descriptor, response)) return { state: 'uncertain' };
  const saved = await advanceOwnerProviderOperation(db, identity, 'completed', response.version);
  return saved ? { state: 'completed', version: response.version } : { state: 'uncertain' };
}
