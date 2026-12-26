import { RUNPOD_DEFAULT_INITIALIZATION_SECONDS } from './runpod_execution_policy.js';
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';
import { loadOwnerRunpodClaimCredential } from './owner_runpod_claim_credentials.js';
import { completeOwnerRunpodExternalStaging } from './owner_runpod_worker_envelope.js';
import { submitVerifiedOwnerRunpod } from './owner_runpod_verified_submit.js';

/** Submit one uploaded owner run, or recover its existing submission fence.
 * This is an internal orchestration operation, not an MCP-facing interface.
 */
export async function submitUploadedOwnerRunpod(env,{owner,runId,planFingerprint,now,fetchImpl=fetch,clock=Date.now}) {
  if (!env?.DB || typeof owner!=='string' || !owner || owner.length>256 || !/^[a-f0-9]{32}$/.test(runId||'') ||
      !/^[a-f0-9]{64}$/.test(planFingerprint||'') || !Number.isSafeInteger(now) || now<0 ||
      typeof fetchImpl!=='function' || typeof clock!=='function')
    throw new Error('OWNER_RUNPOD_SUBMIT_INVALID');
  const existing=await env.DB.prepare(`SELECT state FROM owner_runpod_submissions
    WHERE plan_id=? AND owner_id=? AND plan_fingerprint=?`).bind(runId,owner,planFingerprint).first();
  if (existing) return {state:existing.state==='accepted'?'accepted':'uncertain'};
  const row=await env.DB.prepare(`SELECT p.plan_json,u.worker_plan_json,u.worker_fingerprint,d.metadata_json
    FROM training_plans p JOIN owner_runpod_upload_stages u ON u.plan_id=p.id AND u.owner_id=p.owner_id AND u.fingerprint=p.fingerprint
    JOIN owner_runpod_input_descriptions d ON d.plan_id=p.id AND d.owner_id=p.owner_id AND d.fingerprint=p.fingerprint
    WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND p.dispatch_claimed_at IS NOT NULL
      AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL AND p.dispatch_rejection IS NULL
      AND p.cleanup_confirmed_at IS NULL AND p.provider_result_json IS NULL AND u.state='uploaded' AND d.state='described'`)
    .bind(runId,owner,planFingerprint).first();
  if (!row || typeof row.plan_json!=='string' || typeof row.worker_plan_json!=='string' ||
      typeof row.metadata_json!=='string' || !/^[a-f0-9]{64}$/.test(row.worker_fingerprint||'') ||
      await sha256Hex(JSON.stringify([owner,row.plan_json]))!==planFingerprint) return {state:'unavailable'};
  let plan,worker,staged;
  try {plan=JSON.parse(row.plan_json);worker=JSON.parse(row.worker_plan_json);staged=JSON.parse(row.metadata_json);}
  catch {return {state:'unavailable'};}
  if (plan?.provider!=='runpod_gpu' || plan.execution_kind!=='owner_selected_python' || worker.run_id!==runId ||
      !Number.isSafeInteger(worker.expires_at) || worker.expires_at-now<=RUNPOD_DEFAULT_INITIALIZATION_SECONDS ||
      worker.owner_binding_sha256!==await sha256Hex(owner) || await sha256Hex(canonicalJson(worker))!==row.worker_fingerprint)
    return {state:'unavailable'};
  let binding,envelope,mayHaveSubmitted=false;
  try {
    binding=await loadOwnerRunpodClaimCredential(env.DB,runId,env.RUNPOD_STATE_KEY_B64,now);
    if (!binding || binding.owner!==owner || binding.planFingerprint!==planFingerprint) return {state:'unavailable'};
    envelope={plan:worker,plan_fingerprint:row.worker_fingerprint,staged_inputs:false,
      callback_key_b64:btoa(String.fromCharCode(...binding.key))};
    const ready=await completeOwnerRunpodExternalStaging(env,{owner,runId,planFingerprint,staged,envelope,now,plan});
    if (ready.state!=='ready') return {state:'unavailable'};
    envelope.callback_key_b64='';
    envelope=ready.envelope;
    // After entering the dispatcher, a concurrent invocation or an
    // interrupted database response may already have sent this exact run.
    mayHaveSubmitted=true;
    const result=await submitVerifiedOwnerRunpod(env,{owner,runId,planFingerprint,envelope,fetchImpl,clock});
    if (result.state==='not_sent') {
      const current=await env.DB.prepare(`SELECT state FROM owner_runpod_submissions
        WHERE plan_id=? AND owner_id=? AND plan_fingerprint=?`).bind(runId,owner,planFingerprint).first();
      if (!current) return {state:'unavailable'};
      return {state:current.state==='accepted'?'accepted':'uncertain'};
    }
    return {state:result.state==='accepted'?'accepted':'uncertain'};
  } catch {return {state:mayHaveSubmitted?'uncertain':'unavailable'};}
  finally {
    if (binding?.key instanceof Uint8Array) binding.key.fill(0);
    if (envelope) envelope.callback_key_b64='';
  }
}
