// Callers must authenticate the owner and provide signed adapter operations.
import { claimOwnerKaggleCheckpointExport, beginOwnerKaggleCheckpointExport,
  recordOwnerKaggleExportSender, recordOwnerKaggleExportStopped,
  completeOwnerKaggleCheckpointExport } from './owner_kaggle_export_claim.js';
import { loadOwnerKagglePartialCheckpointContext, loadOwnerKaggleStatusContext,
  ownerKaggleCheckpointArtifactPaths } from './owner_kaggle_receipt.js';
import { loadApprovedTrainingPlan } from './training_plan_state.js';
import { readVerifiedOwnerKaggleExport } from './owner_kaggle_export_receipt.js';
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';

async function savedExport(db, owner, runId) {
  const saved=await readVerifiedOwnerKaggleExport(db,owner,runId);
  return saved ? {state:saved.state,artifact:saved.artifact} : null;
}

function matches(value, context, binding) {
  return value && typeof value==='object' && !Array.isArray(value) && value.owner===context.owner &&
    value.run_id===context.run_id && value.plan_fingerprint===context.fingerprint && value.binding_sha256===binding;
}

// A sender may outlive the partial observation from which it was started.
// Reconstruct its immutable binding from the durable owner-bound claim so
// later provider-result reconciliation does not make the sender unobservable.
async function recoverSending(env,owner,runId,row) {
  const context=await loadOwnerKaggleStatusContext(env.DB,owner,runId,Math.floor(Date.now()/1000));
  const plan=await loadApprovedTrainingPlan(env.DB,owner,runId,context.fingerprint);
  if (!row || row.state!=='sending' || row.owner_id!==owner || row.plan_id!==runId ||
      row.fingerprint!==context.fingerprint || row.source_sha!==context.commit ||
      row.repo_id!==env.OWNER_KAGGLE_EXPORT_HF_REPO ||
      !/^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\/[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/.test(row.repo_id || '') ||
      !/^[a-f0-9]{64}$/.test(row.checkpoint_sha256 || '') ||
      !Number.isSafeInteger(row.checkpoint_size) || row.checkpoint_size<1 || row.checkpoint_size>1024**3 ||
      !Number.isSafeInteger(row.sandbox_intent_at) || row.sandbox_intent_at<1)
    throw new Error('EXPORT_BINDING_INVALID');
  const binding=await sha256Hex(canonicalJson(['kaggle-checkpoint-export-v1',owner,runId,context.fingerprint,
    context.commit,row.repo_id,row.checkpoint_sha256,row.checkpoint_size]));
  if (binding!==row.binding_sha256) throw new Error('EXPORT_BINDING_INVALID');
  return {context:{...context,descriptor:{filename:'checkpoint.pt',size_bytes:row.checkpoint_size,
    sha256:row.checkpoint_sha256},artifact_paths:ownerKaggleCheckpointArtifactPaths(plan)},plan,
    claim:{state:'sending',binding_sha256:binding}};
}

/** Drive one durable export without repeating an ambiguous external write.
 * Callbacks are trusted server-to-adapter operations, never MCP arguments. */
export async function progressOwnerKaggleCheckpointExport(env,owner,runId,adapter,{allowStart=true}={}) {
  if (!adapter || typeof adapter.start!=='function' || typeof adapter.inspect!=='function' ||
      typeof adapter.reconcile!=='function' || typeof allowStart!=='boolean') throw new Error('EXPORT_ADAPTER_INVALID');
  const saved=await savedExport(env.DB,owner,runId);
  // Once an export is already complete, ordinary status must continue to
  // reconcile the training provider and cleanup rather than return early.
  if (saved) return allowStart ? saved : {state:'not_started'};
  const row=await env.DB.prepare(`SELECT * FROM owner_kaggle_checkpoint_exports WHERE plan_id=? AND owner_id=?`)
    .bind(runId,owner).first();
  if (!allowStart && (!row || row.state!=='sending')) return {state:'not_started'};
  const recovered=row?.state==='sending' ? await recoverSending(env,owner,runId,row) : null;
  const claim=recovered?.claim || await claimOwnerKaggleCheckpointExport(env,owner,runId);
  if (claim.state==='blocked') return claim;
  if (claim.state==='completed') return (await savedExport(env.DB,owner,runId)) || {state:'uncertain'};
  const context=recovered?.context || await loadOwnerKagglePartialCheckpointContext(env.DB,owner,runId,Math.floor(Date.now()/1000));
  const plan=recovered?.plan || await loadApprovedTrainingPlan(env.DB,owner,runId,context.fingerprint);
  const {integrity,...receipt}=context;
  const request={run_id:runId,plan_fingerprint:context.fingerprint,approved_plan:plan,
    kaggle_receipt:receipt,export_binding:claim.binding_sha256,artifact_repo:env.OWNER_KAGGLE_EXPORT_HF_REPO};
  let observation;
  if (claim.state==='claimed') {
    if (!allowStart) return {state:'not_started'};
    if (!await beginOwnerKaggleCheckpointExport(env,owner,runId,claim.binding_sha256)) return {state:'uncertain'};
    try { observation=await adapter.start(request); } catch { return {state:'uncertain'}; }
  } else {
    try { observation=await adapter.inspect(request); } catch { return {state:'uncertain'}; }
  }
  if (!matches(observation,context,claim.binding_sha256) || !['running','stopped'].includes(observation.state) ||
      typeof observation.sandbox_id!=='string' || !/^sb-[A-Za-z0-9]{8,128}$/.test(observation.sandbox_id))
    return {state:'uncertain'};
  const existing=await env.DB.prepare(`SELECT sandbox_id,sandbox_stopped_at FROM owner_kaggle_checkpoint_exports
    WHERE plan_id=? AND owner_id=? AND binding_sha256=? AND state='sending'`).bind(runId,owner,claim.binding_sha256).first();
  if (!existing || (existing.sandbox_id && existing.sandbox_id!==observation.sandbox_id)) return {state:'uncertain'};
  if (existing.sandbox_stopped_at && observation.state==='running') return {state:'uncertain'};
  if (!existing.sandbox_stopped_at && !await recordOwnerKaggleExportSender(env.DB,owner,runId,claim.binding_sha256,observation.sandbox_id))
    return {state:'uncertain'};
  if (observation.state==='running') return {state:'running'};
  if (!await recordOwnerKaggleExportStopped(env.DB,owner,runId,claim.binding_sha256,observation.sandbox_id))
    return {state:'uncertain'};
  let verified;
  try { verified=await adapter.reconcile(request,observation.sandbox_id); } catch { return {state:'uncertain'}; }
  if (!matches(verified,context,claim.binding_sha256) || verified.state!=='verified') return {state:'uncertain'};
  try {
    if (!await completeOwnerKaggleCheckpointExport(env.DB,owner,runId,claim.binding_sha256,verified.receipt)) return {state:'uncertain'};
  } catch { return {state:'uncertain'}; }
  return (await savedExport(env.DB,owner,runId)) || {state:'uncertain'};
}
