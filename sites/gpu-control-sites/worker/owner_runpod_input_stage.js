import {runpodInputTables,RUNPOD_SOURCE_BYTES} from './owner_runpod_input_limits.js';
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';
import { putOwnerRunpodInputStream } from './run_artifacts.js';

const HEX32=/^[a-f0-9]{32}$/;
const HEX64=/^[a-f0-9]{64}$/;

/** Trusted dispatcher only. Persist one immutable source or wheelhouse stream.
 * The caller stages a pinned, owner-authorized repository and locked wheels;
 * this function is not exposed as an MCP tool or HTTP upload endpoint.
 * It must run after the worker claim binding is registered but before submit.
 */
export async function stageOwnerRunpodInput(env,{owner,runId,planFingerprint,workerPlan,
  workerFingerprint,ownerBindingSha256,kind,sha256,sizeBytes,body,now,largeInputs=false}) {
  const tables=runpodInputTables(largeInputs);
  if (!env?.DB || typeof owner!=='string' || !owner || owner.length>256 ||
      !HEX32.test(runId||'') || !HEX64.test(planFingerprint||'') || !HEX64.test(workerFingerprint||'') ||
      !HEX64.test(ownerBindingSha256||'') || !HEX64.test(sha256||'') || !['source','wheelhouse'].includes(kind) ||
      !Number.isSafeInteger(sizeBytes) || sizeBytes<1 || sizeBytes>(kind==='source'?RUNPOD_SOURCE_BYTES:tables.archive) ||
      !Number.isSafeInteger(now) || now<0 || !body || !workerPlan || typeof workerPlan!=='object' ||
      Array.isArray(workerPlan) || workerPlan.run_id!==runId || workerPlan.owner_binding_sha256!==ownerBindingSha256 ||
      kind==='source' && workerPlan.source_sha256!==sha256 ||
      await sha256Hex(canonicalJson(workerPlan))!==workerFingerprint) throw new Error('RUNPOD_INPUT_INVALID');
  const reserved=await env.DB.prepare(`INSERT INTO ${tables.inputs}
    (plan_id,owner_id,plan_fingerprint,worker_fingerprint,kind,sha256,size_bytes,state,created_at)
    SELECT c.plan_id,c.owner_id,c.plan_fingerprint,c.worker_fingerprint,?,?,?,'uploading',?
      FROM owner_runpod_execution_claims c JOIN training_plans p
        ON p.id=c.plan_id AND p.owner_id=c.owner_id AND p.fingerprint=c.plan_fingerprint
      WHERE c.plan_id=? AND c.owner_id=? AND c.plan_fingerprint=? AND c.worker_fingerprint=?
        AND c.owner_binding_sha256=? AND c.claimed_at IS NULL AND p.cancelled_at IS NULL
        AND p.cancel_requested_at IS NULL AND p.dispatch_rejection IS NULL AND p.provider_result_json IS NULL
        AND p.cleanup_confirmed_at IS NULL AND json_valid(p.plan_json)
        AND json_extract(p.plan_json,'$.provider')='runpod_gpu'
        AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
    ON CONFLICT(plan_id,kind) DO NOTHING RETURNING plan_id`).bind(kind,sha256,sizeBytes,now,runId,owner,
      planFingerprint,workerFingerprint,ownerBindingSha256).first();
  if (!reserved) throw new Error('RUNPOD_INPUT_RESERVATION_FAILED');
  const key=`runpod/inputs/${runId}/${workerFingerprint}/${kind}/${sha256}`;
  const object=await putOwnerRunpodInputStream(env,{key,body,sha256,
    metadata:{run_id:runId,worker_fingerprint:workerFingerprint,kind,sha256}});
  if (!object || object.size!==sizeBytes) throw new Error('RUNPOD_INPUT_UPLOAD_UNCERTAIN');
  const ready=await env.DB.prepare(`UPDATE ${tables.inputs} SET state='ready' WHERE plan_id=? AND owner_id=?
    AND plan_fingerprint=? AND worker_fingerprint=? AND kind=? AND sha256=? AND size_bytes=? AND state='uploading'
    RETURNING plan_id`).bind(runId,owner,planFingerprint,workerFingerprint,kind,sha256,sizeBytes).first();
  if (!ready) throw new Error('RUNPOD_INPUT_UPLOAD_UNCERTAIN');
  // Record the completed writer even when cancellation raced the R2 put, so
  // terminal cleanup can safely remove it. This check is not a submit claim:
  // the dispatcher must still atomically check admission before dispatch.
  const active=await env.DB.prepare(`SELECT c.plan_id FROM owner_runpod_execution_claims c
    JOIN training_plans p ON p.id=c.plan_id AND p.owner_id=c.owner_id AND p.fingerprint=c.plan_fingerprint
    WHERE c.plan_id=? AND c.owner_id=? AND c.plan_fingerprint=? AND c.worker_fingerprint=?
      AND c.claimed_at IS NULL AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL
      AND p.dispatch_rejection IS NULL AND p.provider_result_json IS NULL AND p.cleanup_confirmed_at IS NULL`)
    .bind(runId,owner,planFingerprint,workerFingerprint).first();
  if (!active) throw new Error('RUNPOD_INPUT_PLAN_INACTIVE');
  return {kind,sha256,size_bytes:sizeBytes,state:'ready'};
}
