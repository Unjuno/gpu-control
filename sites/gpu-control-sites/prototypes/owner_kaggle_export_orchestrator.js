// Offline prototype only: callers must authenticate the owner and provide
// authenticated adapter operations. This module has no public MCP route.
import { claimOwnerKaggleCheckpointExport, beginOwnerKaggleCheckpointExport,
  recordOwnerKaggleExportSender, recordOwnerKaggleExportStopped,
  completeOwnerKaggleCheckpointExport } from './owner_kaggle_export_claim.js';
import { loadOwnerKagglePartialCheckpointContext } from '../worker/owner_kaggle_receipt.js';
import { loadApprovedTrainingPlan } from '../worker/training_plan_state.js';
import { canonicalJson } from '../worker/canonical_json.js';
import { sha256Hex } from '../worker/sha256.js';

async function savedExport(db, owner, runId) {
  const row = await db.prepare(`SELECT e.*,p.plan_json,p.dispatch_claimed_at FROM owner_kaggle_checkpoint_exports e
    JOIN training_plans p ON p.id=e.plan_id AND p.owner_id=e.owner_id AND p.fingerprint=e.fingerprint
    WHERE e.plan_id=? AND e.owner_id=?`).bind(runId,owner).first();
  if (!row || row.state!=='completed') return null;
  let plan, receipt;
  try { plan=JSON.parse(row.plan_json); receipt=JSON.parse(row.receipt_json); } catch { throw new Error('EXPORT_BINDING_INVALID'); }
  const binding=await sha256Hex(canonicalJson(['kaggle-checkpoint-export-v1',owner,runId,row.fingerprint,
    row.source_sha,row.repo_id,row.checkpoint_sha256,row.checkpoint_size]));
  if (await sha256Hex(JSON.stringify([owner,row.plan_json]))!==row.fingerprint || binding!==row.binding_sha256 ||
      row.dispatch_claimed_at==null || !row.sandbox_id || !row.sandbox_stopped_at ||
      plan.provider!=='kaggle' || plan.execution_kind!=='owner_selected_python' || plan.commit!==row.source_sha ||
      !receipt || Object.keys(receipt).sort().join(',')!==['path_in_repo','private','repo_id','repo_type','revision',
        'run_id','service','sha256','size_bytes','source_sha'].sort().join(',') ||
      receipt.service!=='huggingface_hub' || receipt.repo_type!=='model' || receipt.private!==true ||
      receipt.repo_id!==row.repo_id || receipt.run_id!==runId || receipt.source_sha!==row.source_sha ||
      receipt.path_in_repo!==`runs/${runId}/checkpoint.pt` || !/^[a-f0-9]{40}$/.test(receipt.revision || '') ||
      receipt.sha256!==row.checkpoint_sha256 || receipt.size_bytes!==row.checkpoint_size)
    throw new Error('EXPORT_BINDING_INVALID');
  return {state:'completed',artifact:receipt};
}

function matches(value, context, binding) {
  return value && typeof value==='object' && !Array.isArray(value) && value.owner===context.owner &&
    value.run_id===context.run_id && value.plan_fingerprint===context.fingerprint && value.binding_sha256===binding;
}

/** Drive one durable export without repeating an ambiguous external write.
 * Callbacks are trusted server-to-adapter operations, never MCP arguments. */
export async function progressOwnerKaggleCheckpointExport(env,owner,runId,adapter) {
  if (!adapter || typeof adapter.start!=='function' || typeof adapter.inspect!=='function' ||
      typeof adapter.reconcile!=='function') throw new Error('EXPORT_ADAPTER_INVALID');
  const saved=await savedExport(env.DB,owner,runId);
  if (saved) return saved;
  const claim=await claimOwnerKaggleCheckpointExport(env,owner,runId);
  if (claim.state==='blocked') return claim;
  if (claim.state==='completed') return (await savedExport(env.DB,owner,runId)) || {state:'uncertain'};
  const context=await loadOwnerKagglePartialCheckpointContext(env.DB,owner,runId,Math.floor(Date.now()/1000));
  const plan=await loadApprovedTrainingPlan(env.DB,owner,runId,context.fingerprint);
  const {integrity,...receipt}=context;
  const request={run_id:runId,plan_fingerprint:context.fingerprint,approved_plan:plan,
    kaggle_receipt:receipt,export_binding:claim.binding_sha256,artifact_repo:env.OWNER_KAGGLE_EXPORT_HF_REPO};
  let observation;
  if (claim.state==='claimed') {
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
  try { verified=await adapter.reconcile(request); } catch { return {state:'uncertain'}; }
  if (!matches(verified,context,claim.binding_sha256) || verified.state!=='verified') return {state:'uncertain'};
  try {
    if (!await completeOwnerKaggleCheckpointExport(env.DB,owner,runId,claim.binding_sha256,verified.receipt)) return {state:'uncertain'};
  } catch { return {state:'uncertain'}; }
  return (await savedExport(env.DB,owner,runId)) || {state:'uncertain'};
}
