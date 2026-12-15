// Read only an export already completed by the authenticated sender workflow.
// This cannot start an export, prove training success, GPU use, or cleanup.
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';

export async function readVerifiedOwnerKaggleExport(db,owner,runId) {
  if (typeof owner!=='string' || !owner || owner.length>256 ||
      typeof runId!=='string' || !/^[a-f0-9]{32}$/.test(runId)) throw new Error('INVALID_ARGUMENTS');
  const row=await db.prepare(`SELECT e.*,p.plan_json,p.dispatch_claimed_at,p.dispatch_rejection
    FROM owner_kaggle_checkpoint_exports e JOIN training_plans p
      ON p.id=e.plan_id AND p.owner_id=e.owner_id AND p.fingerprint=e.fingerprint
    WHERE e.plan_id=? AND e.owner_id=?`).bind(runId,owner).first();
  if (!row || row.state!=='completed') return null;
  let plan,receipt;
  try {
    if (typeof row.plan_json!=='string' || row.plan_json.length>65536 ||
        typeof row.receipt_json!=='string' || row.receipt_json.length>2048) throw new Error();
    plan=JSON.parse(row.plan_json); receipt=JSON.parse(row.receipt_json);
  } catch { throw new Error('EXPORT_BINDING_INVALID'); }
  const binding=await sha256Hex(canonicalJson(['kaggle-checkpoint-export-v1',owner,runId,row.fingerprint,
    row.source_sha,row.repo_id,row.checkpoint_sha256,row.checkpoint_size]));
  if (!plan || typeof plan!=='object' || Array.isArray(plan) ||
      !/^[a-f0-9]{64}$/.test(row.fingerprint || '') ||
      await sha256Hex(JSON.stringify([owner,row.plan_json]))!==row.fingerprint || binding!==row.binding_sha256 ||
      !Number.isSafeInteger(row.dispatch_claimed_at) || row.dispatch_claimed_at<1 || row.dispatch_rejection!==null ||
      typeof row.sandbox_id!=='string' || !/^sb-[A-Za-z0-9]{8,128}$/.test(row.sandbox_id) ||
      !Number.isSafeInteger(row.sandbox_stopped_at) || row.sandbox_stopped_at<1 ||
      plan.provider!=='kaggle' || plan.execution_kind!=='owner_selected_python' || plan.commit!==row.source_sha ||
      !/^[a-f0-9]{40}$/.test(row.source_sha || '') || !/^[a-f0-9]{64}$/.test(row.checkpoint_sha256 || '') ||
      !Number.isSafeInteger(row.checkpoint_size) || row.checkpoint_size<1 || row.checkpoint_size>1024**3 ||
      typeof row.repo_id!=='string' || !/^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\/[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/.test(row.repo_id) ||
      !receipt || typeof receipt!=='object' || Array.isArray(receipt) ||
      Object.keys(receipt).sort().join(',')!==['path_in_repo','private','repo_id','repo_type','revision',
        'run_id','service','sha256','size_bytes','source_sha'].sort().join(',') ||
      receipt.service!=='huggingface_hub' || receipt.repo_type!=='model' || receipt.private!==true ||
      receipt.repo_id!==row.repo_id || receipt.run_id!==runId || receipt.source_sha!==row.source_sha ||
      receipt.path_in_repo!==`runs/${runId}/checkpoint.pt` || !/^[a-f0-9]{40}$/.test(receipt.revision || '') ||
      receipt.sha256!==row.checkpoint_sha256 || receipt.size_bytes!==row.checkpoint_size)
    throw new Error('EXPORT_BINDING_INVALID');
  return {state:'completed',artifact:receipt,plan_fingerprint:row.fingerprint};
}
