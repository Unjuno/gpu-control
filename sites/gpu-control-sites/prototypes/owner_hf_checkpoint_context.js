// Server-derived input only. This does not submit an evaluation or authorize
// an external request; the caller must use the authenticated adapter channel.
import { loadOwnerHfExecutionContext } from '../worker/owner_hf_execution_context.js';
import { readVerifiedOwnerKaggleExport } from '../worker/owner_kaggle_export_receipt.js';
import { loadOwnerKaggleStatusContext, ownerKaggleCheckpointArtifactPaths } from '../worker/owner_kaggle_receipt.js';
import { loadApprovedTrainingPlan } from '../worker/training_plan_state.js';

export async function loadOwnerHfKaggleExportContext(db,owner,runId,fingerprint,now=Math.floor(Date.now()/1000)) {
  if (!Number.isSafeInteger(now) || now<0) throw new Error('INVALID_ARGUMENTS');
  const evaluation=await loadOwnerHfExecutionContext(db,owner,runId,fingerprint);
  const reference=evaluation.approved_plan.checkpoint_source;
  if (!reference || typeof reference!=='object' || Array.isArray(reference) ||
      Object.keys(reference).sort().join(',')!==['run_id','provider','plan_fingerprint','source_commit','size_bytes','sha256'].sort().join(',') ||
      reference.provider!=='kaggle' || !/^[a-f0-9]{32}$/.test(reference.run_id || '') ||
      !/^[a-f0-9]{64}$/.test(reference.plan_fingerprint || '') || !/^[a-f0-9]{40}$/.test(reference.source_commit || '') ||
      !/^[a-f0-9]{64}$/.test(reference.sha256 || '') || !Number.isSafeInteger(reference.size_bytes) ||
      reference.size_bytes<1 || reference.size_bytes>1024**3) throw new Error('HF_CHECKPOINT_BINDING_INVALID');
  let exported,status,sourcePlan,artifactPaths;
  try {
    exported=await readVerifiedOwnerKaggleExport(db,owner,reference.run_id);
    status=await loadOwnerKaggleStatusContext(db,owner,reference.run_id,now);
    sourcePlan=await loadApprovedTrainingPlan(db,owner,reference.run_id,reference.plan_fingerprint);
    artifactPaths=ownerKaggleCheckpointArtifactPaths(sourcePlan);
  } catch { throw new Error('HF_CHECKPOINT_BINDING_INVALID'); }
  const artifact=exported?.artifact;
  if (!exported || exported.plan_fingerprint!==reference.plan_fingerprint || status.fingerprint!==reference.plan_fingerprint ||
      status.commit!==reference.source_commit || sourcePlan.commit!==reference.source_commit ||
      sourcePlan.provider_max_cost_microusd!==0 || sourcePlan.paid_fallback_allowed!==false ||
      artifact.source_sha!==reference.source_commit || artifact.size_bytes!==reference.size_bytes ||
      artifact.sha256!==reference.sha256) throw new Error('HF_CHECKPOINT_BINDING_INVALID');
  const receipt={...status,artifact_paths:artifactPaths,descriptor:{filename:'checkpoint.pt',
    size_bytes:reference.size_bytes,sha256:reference.sha256}};
  return {...evaluation,source_plan:sourcePlan,kaggle_receipt:receipt,export_receipt:artifact};
}
