import {runpodInputLimits} from './owner_runpod_input_limits.js';
import { RUNPOD_DEFAULT_INITIALIZATION_SECONDS } from './runpod_execution_policy.js';
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';
import { loadOwnerRunpodClaimCredential } from './owner_runpod_claim_credentials.js';
import { validateSubmittedJob } from './runpod_provider.js';
import { loadApprovedTrainingPlan } from './training_approved_plan.js';
import { matchesRunpodRelease } from './owner_runpod_plan.js';

// Trusted caller only. `send` must target the verified endpoint and must not
// retry. A crash after the reservation leaves an intentionally uncertain row.
export async function submitOwnerRunpodOnce(env,{owner,runId,planFingerprint,endpointId,envelope,now,send,clock=Date.now}) {
  if (!env?.DB || typeof owner!=='string' || !owner || owner.length>256 ||
      !/^[a-f0-9]{32}$/.test(runId||'') || !/^[a-f0-9]{64}$/.test(planFingerprint||'') ||
      !/^[A-Za-z0-9_-]{4,128}$/.test(endpointId||'') || !Number.isSafeInteger(now) || now<0 ||
      typeof send!=='function' || !envelope || Object.keys(envelope).sort().join(',')!==
        'callback_key_b64,plan,plan_fingerprint,staged_inputs' || envelope.staged_inputs!==true ||
      envelope.plan?.run_id!==runId || !/^[a-f0-9]{64}$/.test(envelope.plan_fingerprint||'') ||
      !Number.isSafeInteger(envelope.plan?.expires_at) || envelope.plan.expires_at<=now ||
      await sha256Hex(canonicalJson(envelope.plan))!==envelope.plan_fingerprint ||
      envelope.plan.owner_binding_sha256!==await sha256Hex(owner) ||
      !/^[A-Za-z0-9+/]{43}=$/.test(envelope.callback_key_b64||'')) throw new Error('RUNPOD_SUBMISSION_INVALID');
  // Never reserve or send a job whose signed start window may close
  // during normal initialization. Do not extend the approved deadline.
  if (envelope.plan.expires_at-now<=RUNPOD_DEFAULT_INITIALIZATION_SECONDS) return {state:'not_sent'};
  const plan=await loadApprovedTrainingPlan(env.DB,owner,runId,planFingerprint);
  const validFunds=()=>{
    const at=Math.floor(clock()/1000);
    return at>=now && envelope.plan.expires_at-at>RUNPOD_DEFAULT_INITIALIZATION_SECONDS &&
      plan.provider_resource_id===endpointId && matchesRunpodRelease(env,plan,at);
  };
  if (!validFunds()) return {state:'not_sent'};
  let binding;
  try {
    binding=await loadOwnerRunpodClaimCredential(env.DB,runId,env.RUNPOD_STATE_KEY_B64,now);
    const supplied=Uint8Array.from(atob(envelope.callback_key_b64),c=>c.charCodeAt(0));
    const equal=binding && binding.owner===owner && binding.planFingerprint===planFingerprint && supplied.length===32 &&
      supplied.every((value,index)=>value===binding.key[index]);
    supplied.fill(0);
    if (!equal) throw new Error('RUNPOD_SUBMISSION_INVALID');
  } finally {binding?.key?.fill(0);}
  const claimed=await env.DB.prepare(`INSERT INTO owner_runpod_submissions
    (plan_id,owner_id,plan_fingerprint,worker_fingerprint,endpoint_id,state,created_at)
    SELECT c.plan_id,c.owner_id,c.plan_fingerprint,c.worker_fingerprint,?,'sending',?
    FROM owner_runpod_execution_claims c JOIN training_plans p
      ON p.id=c.plan_id AND p.owner_id=c.owner_id AND p.fingerprint=c.plan_fingerprint
    JOIN owner_runpod_claim_credentials k ON k.plan_id=c.plan_id AND k.owner_id=c.owner_id
      AND k.plan_fingerprint=c.plan_fingerprint
    WHERE c.plan_id=? AND c.owner_id=? AND c.plan_fingerprint=? AND c.worker_fingerprint=?
      AND c.owner_binding_sha256=? AND c.claimed_at IS NULL AND k.expires_at>?
      AND p.expires_at>p.dispatch_claimed_at AND p.dispatch_claimed_at<=? AND p.dispatch_claimed_at+1800>?
      AND p.dispatch_claimed_at+1800=? AND p.cancelled_at IS NULL
      AND p.cancel_requested_at IS NULL AND p.dispatch_rejection IS NULL AND p.provider_result_json IS NULL
      AND p.cleanup_confirmed_at IS NULL AND json_valid(p.plan_json)
      AND json_extract(p.plan_json,'$.provider')='runpod_gpu'
      AND json_type(p.plan_json,'$.provider_charge_hard_capped')='true'
      AND json_extract(p.plan_json,'$.funding.automatic_retries')=0
      AND json_extract(p.plan_json,'$.provider_resource_id')=?
      AND (SELECT COUNT(*) FROM ${runpodInputLimits(plan).inputs} i WHERE i.plan_id=c.plan_id AND i.owner_id=c.owner_id
        AND i.plan_fingerprint=c.plan_fingerprint AND i.worker_fingerprint=c.worker_fingerprint
        AND i.kind IN ('source','wheelhouse') AND i.state='ready')=2
    ON CONFLICT(plan_id) DO NOTHING RETURNING plan_id`).bind(endpointId,now,runId,owner,planFingerprint,
      envelope.plan_fingerprint,envelope.plan.owner_binding_sha256,now,now,now,envelope.plan.expires_at,endpointId).first();
  if (!claimed) return {state:'not_sent'};
  if (!validFunds()) return {state:'not_sent'};
  let receipt;
  try {receipt=validateSubmittedJob(await send(endpointId,{input:envelope}));}
  catch {return {state:'uncertain'};}
  try {
    const saved=await env.DB.prepare(`UPDATE owner_runpod_submissions SET state='accepted',provider_job_id=?
      WHERE plan_id=? AND owner_id=? AND plan_fingerprint=? AND worker_fingerprint=? AND state='sending'
      RETURNING plan_id`).bind(receipt.id,runId,owner,planFingerprint,envelope.plan_fingerprint).first();
    return saved ? {state:'accepted',provider_job_id:receipt.id} : {state:'uncertain'};
  } catch {return {state:'uncertain'};}
}
