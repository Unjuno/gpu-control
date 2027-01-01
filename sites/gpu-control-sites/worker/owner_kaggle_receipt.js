// Read-only context assembly. This is not an MCP route or provider transport.
// The caller must authenticate owner and sign its delegation to a trusted,
// disposable readback worker. Never accept a descriptor or provider URL from
// the MCP caller; the selected descriptor comes only from the saved run.
import { sha256Hex } from './sha256.js';
import { RECOVERABLE_CHECKPOINT_FAILURES } from './training_plan_state.js';
import { restoreOwnerProviderOperation } from './owner_provider_dispatch.js';
import { MAX_EXPERIMENT_ARTIFACT_CHUNK_BYTES } from './artifact_transfer_policy.js';

const HEX32 = /^[a-f0-9]{32}$/;
const HEX40 = /^[a-f0-9]{40}$/;
const HEX64 = /^[a-f0-9]{64}$/;
const ACCOUNT = /^[A-Za-z0-9][A-Za-z0-9_-]{0,49}$/;
const ACCELERATORS = new Set(['NvidiaTeslaT4', 'NvidiaL4', 'NvidiaL4X1']);

function validPath(value) {
  return typeof value === 'string' && value.length <= 240 && value.startsWith('artifacts/') &&
    value.split('/').every((part) => part && part !== '.' && part !== '..' && /^[A-Za-z0-9_.-]+$/.test(part));
}

function validCheckpointPath(value) {
  return typeof value === 'string' && value.length <= 240 &&
    /(^|\/)(checkpoint|checkpoints)(\/|$)/i.test(value) &&
    value.split('/').every((part) => part && part !== '.' && part !== '..' && /^[A-Za-z0-9_.-]+$/.test(part));
}

function checkpointDescriptor(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value) || value.filename !== 'checkpoint.pt' ||
      !Number.isSafeInteger(value.size_bytes) || value.size_bytes < 1 || value.size_bytes > 1024 ** 3 ||
      typeof value.sha256 !== 'string' || !HEX64.test(value.sha256)) return null;
  return { filename: 'checkpoint.pt', size_bytes: value.size_bytes, sha256: value.sha256 };
}

export function ownerKaggleCheckpointArtifactPaths(plan) {
  const outputs=plan?.manifest?.outputs;
  if (!['train','evaluate'].includes(plan?.manifest?.task) || !Array.isArray(outputs) || outputs.length>16 ||
      new Set(outputs).size!==outputs.length || !outputs.includes('metrics.json') ||
      !outputs.some(validCheckpointPath) ||
      outputs.some((path)=>path!=='metrics.json' && !validCheckpointPath(path) && !validPath(path)))
    throw new Error('TRAINING_PLAN_INVALID');
  return outputs.filter((path)=>path.startsWith('artifacts/'));
}

/** Resolve status only from the saved plan and completed provider claims. */
export async function loadOwnerKaggleStatusContext(db, owner, runId, now) {
  if (typeof owner !== 'string' || owner.length < 1 || owner.length > 256 ||
      typeof runId !== 'string' || !HEX32.test(runId) || !Number.isSafeInteger(now) || now < 0)
    throw new Error('INVALID_ARGUMENTS');
  const row = await db.prepare(`SELECT fingerprint, plan_json, dispatch_claimed_at, dispatch_rejection
    FROM training_plans WHERE owner_id=? AND id=?`).bind(owner, runId).first();
  if (!row) throw new Error('RUN_NOT_FOUND');
  if (row.dispatch_claimed_at == null || row.dispatch_rejection != null) throw new Error('PROVIDER_BINDING_UNAVAILABLE');
  let plan;
  try {
    if (typeof row.plan_json !== 'string' || row.plan_json.length > 65536 || !HEX64.test(row.fingerprint) ||
        await sha256Hex(JSON.stringify([owner, row.plan_json])) !== row.fingerprint) throw new Error();
    plan = JSON.parse(row.plan_json);
  } catch { throw new Error('TRAINING_PLAN_INVALID'); }
  if (!plan || plan.provider !== 'kaggle' || plan.execution_kind !== 'owner_selected_python' ||
      typeof plan.commit !== 'string' || !HEX40.test(plan.commit) ||
      typeof plan.kaggle_owner !== 'string' || !ACCOUNT.test(plan.kaggle_owner) || !ACCELERATORS.has(plan.accelerator))
    throw new Error('TRAINING_PLAN_INVALID');
  const dataset = await restoreOwnerProviderOperation(db, owner, runId, row.fingerprint, 'kaggle_dataset_create', now);
  const kernel = await restoreOwnerProviderOperation(db, owner, runId, row.fingerprint, 'kaggle_kernel_push', now);
  if (!dataset || !kernel || dataset.state !== 'completed' || !['sending', 'completed'].includes(kernel.state) ||
      !Number.isSafeInteger(dataset.provider_version) || dataset.provider_version < 1 ||
      (kernel.state === 'completed' ? kernel.provider_version !== 1 : kernel.provider_version !== null) ||
      kernel.descriptor.dataset_id !== dataset.descriptor.resource ||
      kernel.descriptor.dataset_version !== dataset.provider_version ||
      kernel.descriptor.resource !== `${plan.kaggle_owner}/gc-run-${runId}` ||
      dataset.descriptor.resource !== `${plan.kaggle_owner}/gc-source-${runId}`) throw new Error('PROVIDER_BINDING_UNAVAILABLE');
  return { owner, run_id: runId, fingerprint: row.fingerprint, commit: plan.commit,
    account: plan.kaggle_owner, version: 1, accelerator: plan.accelerator,
    runner_sha256: kernel.descriptor.runner_sha256 };
}

/** Resolve an unverified descriptor for future bounded full-file verification.
 * This does not authorize an artifact read or establish checkpoint integrity. */
export async function loadOwnerKagglePartialCheckpointContext(db, owner, runId, now) {
  const context = await loadOwnerKaggleStatusContext(db, owner, runId, now);
  const row = await db.prepare(`SELECT plan_json, provider_observation_json, provider_result_json FROM training_plans
    WHERE owner_id=? AND id=? AND fingerprint=?`).bind(owner, runId, context.fingerprint).first();
  let observation, plan;
  try {
    if (!row || row.provider_result_json != null || typeof row.provider_observation_json !== 'string' ||
        row.provider_observation_json.length > 32768) throw new Error();
    observation = JSON.parse(row.provider_observation_json);
    plan = JSON.parse(row.plan_json);
  } catch { throw new Error('RESULT_NOT_READY'); }
  if (observation?.state !== 'cleanup_pending' || observation.checkpoint_state !== 'unverified' ||
      observation.partial_result_reason !== 'CHECKPOINT_EXCEEDS_READ_LIMIT' ||
      !Number.isSafeInteger(observation.checkpoint_reported_size_bytes) ||
      observation.checkpoint_reported_size_bytes < 1 || observation.checkpoint_reported_size_bytes > 1024 ** 3 ||
      typeof observation.checkpoint_reported_sha256 !== 'string' || !HEX64.test(observation.checkpoint_reported_sha256))
    throw new Error('RESULT_NOT_READY');
  const artifactPaths=ownerKaggleCheckpointArtifactPaths(plan);
  const kernel = await restoreOwnerProviderOperation(db, owner, runId, context.fingerprint, 'kaggle_kernel_push', now);
  if (!kernel || kernel.state !== 'completed' || kernel.provider_version !== 1)
    throw new Error('PROVIDER_BINDING_UNAVAILABLE');
  return { ...context, descriptor: { filename: 'checkpoint.pt', size_bytes: observation.checkpoint_reported_size_bytes,
    sha256: observation.checkpoint_reported_sha256 }, artifact_paths: artifactPaths,
    integrity: 'unverified_provider_report' };
}

export async function reserveOwnerKaggleStatus(db, now) {
  if (!Number.isSafeInteger(now) || now < 0) throw new Error('INVALID_ARGUMENTS');
  let reserved;
  try {
    reserved = await db.prepare(`INSERT INTO owner_kaggle_status_limits
      (scope, window_started_at, last_checked_at, call_count) VALUES ('workspace', ?, ?, 1)
      ON CONFLICT(scope) DO UPDATE SET
        window_started_at=CASE WHEN owner_kaggle_status_limits.window_started_at <= excluded.window_started_at - 86400
          THEN excluded.window_started_at ELSE owner_kaggle_status_limits.window_started_at END,
        last_checked_at=excluded.last_checked_at,
        call_count=CASE WHEN owner_kaggle_status_limits.window_started_at <= excluded.window_started_at - 86400
          THEN 1 ELSE owner_kaggle_status_limits.call_count + 1 END
      WHERE owner_kaggle_status_limits.window_started_at <= excluded.window_started_at - 86400
        OR (owner_kaggle_status_limits.call_count < 60
          AND owner_kaggle_status_limits.last_checked_at <= excluded.last_checked_at - 5)`)
      .bind(now, now).run();
  } catch { throw new Error('PROVIDER_STATUS_BUDGET_UNAVAILABLE'); }
  if (reserved?.meta?.changes !== 1) throw new Error('PROVIDER_STATUS_RATE_LIMITED');
}

export async function readOwnerKaggleStatus(db, owner, runId, now, delegate, {release=false}={}) {
  if (typeof delegate !== 'function') throw new Error('INVALID_ARGUMENTS');
  const context = await loadOwnerKaggleStatusContext(db, owner, runId, now);
  await reserveOwnerKaggleStatus(db, now);
  let value;
  try { value = await delegate(context); } catch { throw new Error('PROVIDER_READBACK_UNAVAILABLE'); }
  if (value?.state === 'error' && value.reason === 'KAGGLE_KERNEL_READ_FORBIDDEN' &&
      Object.keys(value).length === 2) throw new Error('KAGGLE_KERNEL_READ_FORBIDDEN');
  if (!value || typeof value !== 'object' || Array.isArray(value) ||
      Object.keys(value).sort().join(',') !== (release
        ? 'binding_verified,gpu_reservation,kernel_id,private,provider_state,runner_sha256,state,version'
        : 'binding_verified,kernel_id,private,provider_state,runner_sha256,state,version') ||
      (release && !['unknown','present','none'].includes(value.gpu_reservation)) ||
      value.kernel_id !== `${context.account}/gc-run-${runId}` || value.version !== context.version ||
      value.runner_sha256 !== context.runner_sha256 || value.private !== true || value.binding_verified !== true ||
      !(value.state === 'staging' && ['queued', 'pending'].includes(value.provider_state) ||
        value.state === 'running' && value.provider_state === 'running' ||
        value.state === 'cleanup_pending' && ['complete', 'error', 'cancelled'].includes(value.provider_state)))
    throw new Error('PROVIDER_RESULT_INVALID');
  return { state: value.state, provider_state: value.provider_state,
    ...(release ? {gpu_reservation:value.gpu_reservation} : {}) };
}

/** Persist verified readback against the completed immutable kernel claim.
 * A terminal provider state is not cleanup or financial settlement. */
export async function recordOwnerKaggleKernelObservation(db, owner, runId, fingerprint, value, now) {
  if (typeof owner !== 'string' || !HEX32.test(runId) || !HEX64.test(fingerprint) ||
      !Number.isSafeInteger(now) || now < 0 || !value ||
      !(value.state === 'staging' && ['queued','pending'].includes(value.provider_state) ||
        value.state === 'running' && value.provider_state === 'running' ||
        value.state === 'cleanup_pending' && ['complete','error','cancelled'].includes(value.provider_state)))
    throw new Error('PROVIDER_RESULT_INVALID');
  await db.prepare(`INSERT INTO owner_kaggle_kernel_observations
      (plan_id,owner_id,fingerprint,binding_sha256,provider_version,provider_state,observed_at)
    SELECT c.plan_id,c.owner_id,c.fingerprint,c.binding_sha256,c.provider_version,?,?
      FROM owner_provider_operation_claims c JOIN training_plans p
        ON p.id=c.plan_id AND p.owner_id=c.owner_id AND p.fingerprint=c.fingerprint
      WHERE c.plan_id=? AND c.owner_id=? AND c.fingerprint=? AND c.operation='kaggle_kernel_push'
        AND c.state='completed' AND c.provider_version=1 AND p.dispatch_claimed_at IS NOT NULL
        AND p.dispatch_rejection IS NULL AND json_extract(p.plan_json,'$.provider')='kaggle'
        AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
    ON CONFLICT(plan_id) DO UPDATE SET provider_state=excluded.provider_state,observed_at=excluded.observed_at
      WHERE owner_kaggle_kernel_observations.owner_id=excluded.owner_id
        AND owner_kaggle_kernel_observations.fingerprint=excluded.fingerprint
        AND owner_kaggle_kernel_observations.binding_sha256=excluded.binding_sha256
        AND owner_kaggle_kernel_observations.provider_version=excluded.provider_version
        AND (owner_kaggle_kernel_observations.observed_at<excluded.observed_at OR
          (owner_kaggle_kernel_observations.observed_at=excluded.observed_at AND
           excluded.provider_state IN ('queued','pending','running') AND
           owner_kaggle_kernel_observations.provider_state IN ('complete','error','cancelled')))`)
    .bind(value.provider_state,now,runId,owner,fingerprint).run();
}

/** Read bounded, fully hashed output only for the saved terminal Kaggle run. */
export async function readOwnerKaggleOutput(db, owner, runId, now, delegate) {
  if (typeof delegate !== 'function') throw new Error('INVALID_ARGUMENTS');
  const context = await loadOwnerKaggleStatusContext(db, owner, runId, now);
  const row = await db.prepare(`SELECT plan_json, provider_observation_json FROM training_plans
    WHERE id=? AND owner_id=? AND fingerprint=?`).bind(runId, owner, context.fingerprint).first();
  let plan, observation;
  try { plan = JSON.parse(row.plan_json); observation = JSON.parse(row.provider_observation_json); }
  catch { throw new Error('RESULT_NOT_READY'); }
  const outputs = plan?.manifest?.outputs;
  const requiresCheckpoint = plan?.manifest?.task !== 'evaluate';
  if (observation?.state !== 'cleanup_pending' || !Array.isArray(outputs) || outputs.length > 16 ||
      new Set(outputs).size !== outputs.length || !outputs.includes('metrics.json') ||
      requiresCheckpoint && !outputs.some(validCheckpointPath) || outputs.some((path) => path !== 'metrics.json' &&
        !validCheckpointPath(path) && !validPath(path))) throw new Error('RESULT_NOT_READY');
  const kernel = await restoreOwnerProviderOperation(db, owner, runId, context.fingerprint, 'kaggle_kernel_push', now);
  if (!kernel || kernel.state !== 'completed' || kernel.provider_version !== 1) throw new Error('PROVIDER_BINDING_UNAVAILABLE');
  const paths = outputs.filter((path) => path.startsWith('artifacts/'));
  await reserveOwnerKaggleStatus(db, now);
  let value;
  try { value = await delegate({ ...context, artifact_paths: paths }); }
  catch { throw new Error('PROVIDER_READBACK_UNAVAILABLE'); }
  const sample = {};
  if (value && Object.hasOwn(value, 'kaggle_process_sm_observed')) {
    if (value.kaggle_process_sm_observed !== true) throw new Error('PROVIDER_RESULT_INVALID');
    sample.kaggle_process_sm_observed = true;
    value = {...value};
    delete value.kaggle_process_sm_observed;
  }
  if (value?.state === 'cleanup_pending') {
    const expected = ['state','provider_state','metrics','checkpoint_state','checkpoint_reported_size_bytes','checkpoint_reported_sha256',
      'partial_result_reason','gpu_used','kernel_id','version','runner_sha256','binding_verified','private'];
    const metric = value.metrics;
    if (Object.keys(value).length !== expected.length || expected.some((key) => !Object.hasOwn(value,key)) ||
        value.provider_state !== 'complete' || value.checkpoint_state !== 'unverified' ||
        value.partial_result_reason !== 'CHECKPOINT_EXCEEDS_READ_LIMIT' || value.gpu_used !== null ||
        !Number.isSafeInteger(value.checkpoint_reported_size_bytes) || value.checkpoint_reported_size_bytes < 1 ||
        typeof value.checkpoint_reported_sha256 !== 'string' || !HEX64.test(value.checkpoint_reported_sha256) ||
        value.checkpoint_reported_size_bytes > 1024 ** 3 || value.kernel_id !== `${context.account}/gc-run-${runId}` ||
        value.version !== 1 || value.runner_sha256 !== context.runner_sha256 || value.private !== true || value.binding_verified !== true ||
        !metric || typeof metric !== 'object' || Array.isArray(metric) ||
        Object.keys(metric).sort().join(',') !== 'filename,sha256,size_bytes,values' || metric.filename !== 'metrics.json' ||
        !Number.isSafeInteger(metric.size_bytes) || metric.size_bytes < 1 || metric.size_bytes > 8192 ||
        typeof metric.sha256 !== 'string' || !HEX64.test(metric.sha256) || !metric.values ||
        typeof metric.values !== 'object' || Array.isArray(metric.values) ||
        Object.keys(metric.values).length < 1 || Object.keys(metric.values).length > 64 ||
        Object.entries(metric.values).some(([key,item]) => !/^[A-Za-z][A-Za-z0-9_.-]{0,63}$/.test(key) ||
          !(typeof item === 'boolean' || typeof item === 'number' && Number.isFinite(item) ||
            typeof item === 'string' && new TextEncoder().encode(item).length <= 256)))
      throw new Error('PROVIDER_RESULT_INVALID');
    return {...sample, state:'cleanup_pending', provider_state:'complete', metrics:metric, checkpoint_state:'unverified',
      checkpoint_reported_size_bytes:value.checkpoint_reported_size_bytes,
      checkpoint_reported_sha256:value.checkpoint_reported_sha256,
      partial_result_reason:'CHECKPOINT_EXCEEDS_READ_LIMIT', gpu_used:null, cleanup:'unknown'};
  }
  const keys = ['state','gpu_used','exit_code','checkpoint','metrics','artifacts','output','output_truncated',
    'kernel_id','version','runner_sha256','binding_verified','private'];
  if (!value || typeof value !== 'object' || Array.isArray(value) ||
      Object.keys(value).some((key) => !keys.includes(key) && key !== 'failure_code') ||
      keys.some((key) => !Object.hasOwn(value, key)) || !['completed_gpu_unverified','failed'].includes(value.state) ||
      value.gpu_used !== null || value.kernel_id !== `${context.account}/gc-run-${runId}` ||
      value.version !== 1 || value.runner_sha256 !== context.runner_sha256 ||
      value.private !== true || value.binding_verified !== true ||
      !(value.exit_code === null || Number.isSafeInteger(value.exit_code) && value.exit_code >= 0 && value.exit_code <= 255) ||
      typeof value.output !== 'string' || new TextEncoder().encode(value.output).length > 8192 ||
      typeof value.output_truncated !== 'boolean' ||
      (value.failure_code !== undefined && (typeof value.failure_code !== 'string' || !/^[A-Z][A-Z0-9_]{0,127}$/.test(value.failure_code))))
    throw new Error('PROVIDER_RESULT_INVALID');
  if (value.checkpoint !== null && (!checkpointDescriptor(value.checkpoint) ||
      Object.keys(value.checkpoint).sort().join(',') !== 'filename,sha256,size_bytes')) throw new Error('PROVIDER_RESULT_INVALID');
  const metrics = value.metrics;
  if (metrics !== null && (!metrics || typeof metrics !== 'object' || Array.isArray(metrics) ||
      Object.keys(metrics).sort().join(',') !== 'filename,sha256,size_bytes,values' || metrics.filename !== 'metrics.json' ||
      !Number.isSafeInteger(metrics.size_bytes) || metrics.size_bytes < 1 || metrics.size_bytes > 8192 ||
      typeof metrics.sha256 !== 'string' || !HEX64.test(metrics.sha256) || !metrics.values ||
      typeof metrics.values !== 'object' || Array.isArray(metrics.values) ||
      Object.keys(metrics.values).length < 1 || Object.keys(metrics.values).length > 64 ||
      Object.entries(metrics.values).some(([key, item]) => !/^[A-Za-z][A-Za-z0-9_.-]{0,63}$/.test(key) ||
        !(typeof item === 'boolean' || typeof item === 'number' && Number.isFinite(item) ||
          typeof item === 'string' && new TextEncoder().encode(item).length <= 256)))) throw new Error('PROVIDER_RESULT_INVALID');
  if (!Array.isArray(value.artifacts) || value.artifacts.length > paths.length) throw new Error('PROVIDER_RESULT_INVALID');
  const seen = new Set();
  for (const item of value.artifacts) {
    if (!item || typeof item !== 'object' || Array.isArray(item) ||
        Object.keys(item).sort().join(',') !== 'artifact_id,path,sha256,size_bytes' || !paths.includes(item.path) ||
        seen.has(item.path) || item.artifact_id !== await sha256Hex(item.path) || typeof item.sha256 !== 'string' ||
        !HEX64.test(item.sha256) || !Number.isSafeInteger(item.size_bytes) || item.size_bytes < 1 || item.size_bytes > 256 * 1024 ** 2)
      throw new Error('PROVIDER_RESULT_INVALID');
    seen.add(item.path);
  }
  if (value.state === 'completed_gpu_unverified' && (value.exit_code !== 0 || requiresCheckpoint && !value.checkpoint || !metrics ||
      seen.size !== paths.length || value.failure_code !== undefined) ||
      value.state === 'failed' && value.exit_code === 0 && value.failure_code === undefined)
    throw new Error('PROVIDER_RESULT_INVALID');
  return { ...sample, state:value.state, ...(value.state === 'completed_gpu_unverified' ? { gpu_used:null } : {}),
    exit_code:value.exit_code, checkpoint:value.checkpoint, metrics,
    artifacts:value.artifacts, output:value.output, output_truncated:value.output_truncated,
    ...(value.failure_code ? { failure_code:value.failure_code } : {}), cleanup:'unknown' };
}

export async function loadOwnerKaggleChunkContext(db, owner, runId, selection, now, allowUnconfirmedCleanup = false) {
  if (typeof owner !== 'string' || owner.length < 1 || owner.length > 256 ||
      typeof runId !== 'string' || !HEX32.test(runId) ||
      typeof selection !== 'string' || selection !== 'checkpoint' && !HEX64.test(selection) ||
      !Number.isSafeInteger(now) || now < 0) throw new Error('INVALID_ARGUMENTS');
  const row = await db.prepare(`SELECT fingerprint, plan_json, provider_result_json, dispatch_claimed_at,
      dispatch_rejection, cleanup_confirmed_at FROM training_plans WHERE owner_id=? AND id=?`)
    .bind(owner, runId).first();
  if (!row) throw new Error('RUN_NOT_FOUND');
  const cleanupConfirmed = Number.isSafeInteger(row.cleanup_confirmed_at) && row.cleanup_confirmed_at >= 1;
  if (row.dispatch_claimed_at == null || row.dispatch_rejection != null ||
      (!cleanupConfirmed && !(allowUnconfirmedCleanup === true && row.cleanup_confirmed_at === null)) ||
      typeof row.provider_result_json !== 'string' || row.provider_result_json.length > 65536) {
    throw new Error('RESULT_NOT_READY');
  }
  let plan, result;
  try {
    if (typeof row.plan_json !== 'string' || row.plan_json.length > 65536 ||
        !HEX64.test(row.fingerprint) || await sha256Hex(JSON.stringify([owner, row.plan_json])) !== row.fingerprint)
      throw new Error();
    plan = JSON.parse(row.plan_json);
  } catch { throw new Error('TRAINING_PLAN_INVALID'); }
  try { result = JSON.parse(row.provider_result_json); } catch { throw new Error('RESULT_NOT_READY'); }
  if (!plan || plan.provider !== 'kaggle' || plan.execution_kind !== 'owner_selected_python' ||
      typeof plan.commit !== 'string' || !HEX40.test(plan.commit) ||
      typeof plan.kaggle_owner !== 'string' || !ACCOUNT.test(plan.kaggle_owner) ||
      !ACCELERATORS.has(plan.accelerator) || !Array.isArray(plan.manifest?.outputs)) {
    throw new Error('TRAINING_PLAN_INVALID');
  }
  const outputs = plan.manifest.outputs;
  const requiresCheckpoint = plan.manifest.task !== 'evaluate';
  if (outputs.length > 16 || outputs.some((path) => typeof path !== 'string') ||
      new Set(outputs).size !== outputs.length || !outputs.includes('metrics.json') ||
      requiresCheckpoint && !outputs.some(validCheckpointPath) ||
      outputs.some((path) => path !== 'metrics.json' && !validCheckpointPath(path) && !validPath(path))) {
    throw new Error('TRAINING_PLAN_INVALID');
  }
  const artifactPaths = outputs.filter((path) => path.startsWith('artifacts/'));
  const savedCheckpoint = checkpointDescriptor(result?.checkpoint);
  const successful = result?.state === 'succeeded' && result.gpu_used === true ||
    result?.state === 'completed_gpu_unverified' && result.gpu_used === null && result.exit_code === 0;
  const recoverable = result?.state === 'failed' && RECOVERABLE_CHECKPOINT_FAILURES.has(result.failure_code);
  if (!cleanupConfirmed && !(result?.state === 'completed_gpu_unverified' && result.gpu_used === null && result.exit_code === 0))
    throw new Error('RESULT_NOT_READY');
  if ((!successful && !recoverable) || !savedCheckpoint && (requiresCheckpoint || selection === 'checkpoint'))
    throw new Error('RESULT_NOT_READY');
  let selected = savedCheckpoint;
  if (selection !== 'checkpoint') {
    if (!successful || !Array.isArray(result.artifacts) || result.artifacts.length > 14)
      throw new Error('ARTIFACT_NOT_AVAILABLE');
    const candidates = result.artifacts.filter((item) => item?.artifact_id === selection);
    if (candidates.length !== 1) throw new Error('ARTIFACT_NOT_AVAILABLE');
    const item = candidates[0];
    if (!validPath(item.path) || !artifactPaths.includes(item.path) || await sha256Hex(item.path) !== selection ||
        !Number.isSafeInteger(item.size_bytes) || item.size_bytes < 1 || item.size_bytes > 256 * 1024 ** 2 ||
        typeof item.sha256 !== 'string' || !HEX64.test(item.sha256)) throw new Error('ARTIFACT_NOT_AVAILABLE');
    selected = { artifact_id: selection, path: item.path, size_bytes: item.size_bytes, sha256: item.sha256 };
  }
  const dataset = await restoreOwnerProviderOperation(db, owner, runId, row.fingerprint, 'kaggle_dataset_create', now);
  const kernel = await restoreOwnerProviderOperation(db, owner, runId, row.fingerprint, 'kaggle_kernel_push', now);
  if (!dataset || !kernel || dataset.state !== 'completed' || kernel.state !== 'completed' ||
      !Number.isSafeInteger(dataset.provider_version) || dataset.provider_version < 1 || kernel.provider_version !== 1 ||
      kernel.descriptor.dataset_id !== dataset.descriptor.resource ||
      kernel.descriptor.dataset_version !== dataset.provider_version ||
      kernel.descriptor.resource !== `${plan.kaggle_owner}/gc-run-${runId}` ||
      dataset.descriptor.resource !== `${plan.kaggle_owner}/gc-source-${runId}`) {
    throw new Error('PROVIDER_BINDING_UNAVAILABLE');
  }
  return { owner, run_id: runId, fingerprint: row.fingerprint, commit: plan.commit,
    account: plan.kaggle_owner, version: kernel.provider_version, accelerator: plan.accelerator,
    runner_sha256: kernel.descriptor.runner_sha256, artifact_paths: artifactPaths, descriptor: selected };
}

/** Read one range using only the saved owner-bound receipt and a trusted delegate. */
export async function readOwnerKaggleChunk(db, owner, runId, selection, offset, maxBytes, now, delegate, allowUnconfirmedCleanup = false, {partial = false} = {}) {
  if (!Number.isSafeInteger(offset) || offset < 0 || !Number.isSafeInteger(maxBytes) ||
      maxBytes < 1 || maxBytes > MAX_EXPERIMENT_ARTIFACT_CHUNK_BYTES || typeof delegate !== 'function')
    throw new Error('INVALID_ARGUMENTS');
  if (typeof partial !== 'boolean' || partial && (selection !== 'checkpoint' || allowUnconfirmedCleanup !== true))
    throw new Error('INVALID_ARGUMENTS');
  const context = partial ? await loadOwnerKagglePartialCheckpointContext(db, owner, runId, now)
    : await loadOwnerKaggleChunkContext(db, owner, runId, selection, now, allowUnconfirmedCleanup);
  const descriptor = context.descriptor;
  if (offset >= descriptor.size_bytes) throw new Error('INVALID_ARGUMENTS');
  const end = Math.min(offset + maxBytes, descriptor.size_bytes);
  // The unreleased early-read lane has a conservative shared call limit; it
  // is not a dollar ceiling. Do not throttle the existing post-cleanup lane.
  if (allowUnconfirmedCleanup === true) {
    const row = await db.prepare('SELECT cleanup_confirmed_at FROM training_plans WHERE owner_id=? AND id=?')
      .bind(owner, runId).first();
    if (row?.cleanup_confirmed_at === null) await reserveOwnerKaggleStatus(db, now);
  }
  let response;
  const {integrity: _partialIntegrity, ...receipt} = context;
  try { response = await delegate(receipt, { offset, max_bytes: maxBytes }); }
  catch { throw new Error('PROVIDER_READBACK_UNAVAILABLE'); }
  const chunk = response?.chunk;
  const artifact = Object.hasOwn(descriptor, 'artifact_id');
  const required = ['data', 'eof', 'integrity', 'next_offset', 'offset', 'sha256', 'size_bytes',
    ...(artifact ? ['artifact_id', 'path'] : [])].sort().join(',');
  if (!response || response.state !== 'succeeded' || response.kernel_id !== `${context.account}/gc-run-${runId}` ||
      response.version !== context.version || response.runner_sha256 !== context.runner_sha256 ||
      response.private !== true || response.binding_verified !== true || !chunk || typeof chunk !== 'object' ||
      Array.isArray(chunk) || Object.keys(chunk).sort().join(',') !== required ||
      chunk.offset !== offset || chunk.next_offset !== end || chunk.eof !== (end === descriptor.size_bytes) ||
      chunk.size_bytes !== descriptor.size_bytes || chunk.sha256 !== descriptor.sha256 ||
      chunk.integrity !== 'unverified_until_full_file_sha256_matches' ||
      (artifact && (chunk.artifact_id !== descriptor.artifact_id || chunk.path !== descriptor.path)) ||
      typeof chunk.data !== 'string' || chunk.data.length > 32768 || !/^[A-Za-z0-9+/]*={0,2}$/.test(chunk.data)) {
    throw new Error('PROVIDER_RESULT_INVALID');
  }
  try {
    const decoded = atob(chunk.data);
    if (decoded.length !== end - offset || btoa(decoded) !== chunk.data) throw new Error();
  } catch { throw new Error('PROVIDER_RESULT_INVALID'); }
  return { ...chunk };
}
