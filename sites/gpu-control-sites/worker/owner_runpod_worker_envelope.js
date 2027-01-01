import { validRunpodProfiles } from './owner_runpod_profiles.js';
import {largeRunpodInputs,runpodInputLimits,RUNPOD_MAX_ARCHIVE,RUNPOD_SOURCE_BYTES} from './owner_runpod_input_limits.js';
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';
import { registerOwnerRunpodExecution } from './owner_runpod_execution_claim.js';
import { storeOwnerRunpodClaimCredential } from './owner_runpod_claim_credentials.js';
import { stageOwnerRunpodInput } from './owner_runpod_input_stage.js';
import { OWNER_RUNPOD_PREPARATION_SECONDS } from './owner_runpod_plan.js';

const H32=/^[a-f0-9]{32}$/;
const H40=/^[a-f0-9]{40}$/;
const H64=/^[a-f0-9]{64}$/;
const PART=/^[A-Za-z0-9_.-]+$/;
function relative(value,suffix='') {
  return typeof value==='string' && value.length>0 && value.length<=240 && !value.startsWith('/') &&
    value.endsWith(suffix) && value.split('/').every(p=>p!=='.' && p!=='..' && PART.test(p));
}
function output(value) {
  return relative(value) && (value==='metrics.json' || /(^|\/)(checkpoint|checkpoints)(\/|$)/i.test(value) ||
    value.startsWith('artifacts/') && value.split('/').length>=2);
}
function encode(value) {return btoa(String.fromCharCode(...value));}

/** Prepare trusted, pinned inputs for an already claimed paid owner plan.
 * `staged` is the result of a separately authenticated GitHub-commit and
 * hash-locked wheel stager. It must never be supplied by workload code or an
 * MCP argument. This helper neither contacts RunPod nor submits a job.
 * The returned payload contains a one-run secret and is for the trusted
 * provider transport only; callers must never log or expose it to MCP.
 */
export async function prepareOwnerRunpodWorkerEnvelope(env,{owner,runId,planFingerprint,staged,now,externalStaging=false}) {
  if (!env?.DB || typeof owner!=='string' || !owner || owner.length>256 || !H32.test(runId||'') ||
      !H64.test(planFingerprint||'') || !Number.isSafeInteger(now) || now<0 || !staged ||
      !H64.test(staged.source?.sha256||'') || !H64.test(staged.wheelhouse?.sha256||'') ||
      !H64.test(staged.wheelhouse_digest||'') || !Number.isSafeInteger(staged.source?.size_bytes) ||
      staged.source.size_bytes<1 || staged.source.size_bytes>RUNPOD_SOURCE_BYTES ||
      !Number.isSafeInteger(staged.wheelhouse?.size_bytes) || staged.wheelhouse.size_bytes<1 ||
      staged.wheelhouse.size_bytes>RUNPOD_MAX_ARCHIVE || typeof externalStaging!=='boolean' ||
      !externalStaging && (!staged.source?.body || !staged.wheelhouse?.body))
    throw new Error('RUNPOD_WORKER_INPUT_INVALID');
  const row=await env.DB.prepare(`SELECT p.plan_json,p.expires_at,p.dispatch_claimed_at FROM training_plans p
    JOIN training_authorizations a ON a.plan_id=p.id AND a.owner_id=p.owner_id AND a.fingerprint=p.fingerprint
    WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND p.dispatch_claimed_at IS NOT NULL
      AND p.dispatch_rejection IS NULL AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL
      AND p.provider_result_json IS NULL AND p.cleanup_confirmed_at IS NULL
      AND a.authorized_by=p.owner_id AND a.consumed_at=p.dispatch_claimed_at
      AND a.authorized_at IS NOT NULL AND a.authorized_at<=p.dispatch_claimed_at AND a.expires_at>p.dispatch_claimed_at`)
    .bind(runId,owner,planFingerprint).first();
  if (!row || typeof row.plan_json!=='string' || await sha256Hex(JSON.stringify([owner,row.plan_json]))!==planFingerprint ||
      !Number.isSafeInteger(row.expires_at) || !Number.isSafeInteger(row.dispatch_claimed_at) ||
      row.expires_at<=row.dispatch_claimed_at || row.expires_at>row.dispatch_claimed_at+3600 ||
      now<row.dispatch_claimed_at || now>=row.dispatch_claimed_at+OWNER_RUNPOD_PREPARATION_SECONDS)
    throw new Error('RUNPOD_WORKER_PLAN_INVALID');
  let p; try {p=JSON.parse(row.plan_json);} catch {throw new Error('RUNPOD_WORKER_PLAN_INVALID');}
  if (staged.wheelhouse.size_bytes>runpodInputLimits(p).archive || (largeRunpodInputs(p) && !externalStaging))
    throw new Error('RUNPOD_WORKER_INPUT_INVALID');
  const m=p?.manifest, args=m?.arguments??[], outputs=m?.outputs;
  if (p?.provider!=='runpod_gpu' || p.execution_kind!=='owner_selected_python' ||
      typeof p.repository!=='string' || !/^[A-Za-z0-9][A-Za-z0-9-]{0,38}\/[A-Za-z0-9_.-]{1,100}$/.test(p.repository) ||
      ['.','..'].includes(p.repository.split('/')[1]) || !H40.test(p.commit||'') ||
      !H64.test(p.manifest_sha256||'') || !H64.test(p.lock_sha256||'') || staged.repository!==p.repository ||
      staged.commit!==p.commit || staged.manifest_sha256!==p.manifest_sha256 || staged.lock_sha256!==p.lock_sha256 ||
      !m || m.schema_version!==1 || !['train','evaluate'].includes(m.task) || m.python_version!=='3.12' ||
      !relative(m.entrypoint,'.py') || !relative(m.dependencies_lock,'.lock') ||
      p.dependencies_lock!==m.dependencies_lock || !Array.isArray(args) || args.length>16 ||
      args.some(x=>typeof x!=='string' || !x || new TextEncoder().encode(x).length>256 || /[\x00-\x1f\x7f]/.test(x)) ||
      !Array.isArray(outputs) || outputs.length>16 || !outputs.includes('metrics.json') ||
      outputs.some(x=>!output(x)) || new Set(outputs).size!==outputs.length ||
      m.task==='train' && !outputs.some(x=>/(^|\/)(checkpoint|checkpoints)(\/|$)/i.test(x)) ||
      !validRunpodProfiles(m.gpu_profiles) || !m.gpu_profiles.includes(p.gpu_profile) ||
      !Number.isSafeInteger(p.runtime_seconds) || p.runtime_seconds<1 || p.runtime_seconds>3000 ||
      !Number.isSafeInteger(p.max_cost_microusd) || p.max_cost_microusd<1 || p.max_cost_microusd>1_000_000 ||
      !/^sha256:[a-f0-9]{64}$/.test(p.image_digest||'')) throw new Error('RUNPOD_WORKER_PLAN_INVALID');
  const ownerBindingSha256=await sha256Hex(owner);
  const workerPlan={schema_version:1,run_id:runId,owner_binding_sha256:ownerBindingSha256,
    repository:p.repository,commit:p.commit,source_sha256:staged.source.sha256,manifest_sha256:p.manifest_sha256,
    dependencies_lock:p.dependencies_lock,lock_sha256:p.lock_sha256,wheelhouse_sha256:staged.wheelhouse_digest,
    entrypoint:m.entrypoint,arguments:args,outputs,gpu:p.gpu_profile,runtime_seconds:p.runtime_seconds,
    max_cost_microusd:p.max_cost_microusd,image_digest:p.image_digest,
    expires_at:row.dispatch_claimed_at+OWNER_RUNPOD_PREPARATION_SECONDS};
  const workerFingerprint=await sha256Hex(canonicalJson(workerPlan));
  const binding={owner,runId,planFingerprint,workerFingerprint,ownerBindingSha256,now};
  const keyBytes=crypto.getRandomValues(new Uint8Array(32));
  const keyId=crypto.randomUUID().replaceAll('-','');
  try {
    if (!await registerOwnerRunpodExecution(env.DB,binding)) throw new Error('RUNPOD_WORKER_CLAIM_BINDING_FAILED');
    if (!await storeOwnerRunpodClaimCredential(env.DB,{...binding,keyId,keyBytes,stateKey:env.RUNPOD_STATE_KEY_B64,
      expiresAt:Math.min(now+4860,workerPlan.expires_at+p.runtime_seconds+60)})) throw new Error('RUNPOD_WORKER_CREDENTIAL_FAILED');
    if (!externalStaging) {
      for (const kind of ['source','wheelhouse']) {
        const input=staged[kind];
        await stageOwnerRunpodInput(env,{...binding,workerPlan,kind,sha256:input.sha256,
          sizeBytes:input.size_bytes,body:input.body});
      }
    }
    return {plan:workerPlan,plan_fingerprint:workerFingerprint,staged_inputs:!externalStaging,callback_key_b64:encode(keyBytes)};
  } finally {keyBytes.fill(0);}
}

/** Finish external staging only after both exact input receipts are durable.
 * `staged` must be the trusted CPU preflight result, never MCP input. A lost
 * response is reconciled from D1; this function does not upload or submit.
 */
export async function completeOwnerRunpodExternalStaging(env,{owner,runId,planFingerprint,staged,envelope,now,plan}) {
  if (!env?.DB || typeof owner!=='string' || !owner || owner.length>256 || !H32.test(runId||'') ||
      !H64.test(planFingerprint||'') || !Number.isSafeInteger(now) || now<0 || !envelope ||
      Object.keys(envelope).sort().join(',')!=='callback_key_b64,plan,plan_fingerprint,staged_inputs' ||
      envelope.staged_inputs!==false || !H64.test(envelope.plan_fingerprint||'') ||
      !/^[A-Za-z0-9+/]{43}=$/.test(envelope.callback_key_b64||'') ||
      !envelope.plan || envelope.plan.run_id!==runId ||
      await sha256Hex(canonicalJson(envelope.plan))!==envelope.plan_fingerprint ||
      envelope.plan.owner_binding_sha256!==await sha256Hex(owner) ||
      !staged || staged.repository!==envelope.plan.repository || staged.commit!==envelope.plan.commit ||
      staged.manifest_sha256!==envelope.plan.manifest_sha256 || staged.lock_sha256!==envelope.plan.lock_sha256 ||
      staged.wheelhouse_digest!==envelope.plan.wheelhouse_sha256 ||
      staged.source?.sha256!==envelope.plan.source_sha256) throw new Error('RUNPOD_EXTERNAL_STAGE_INVALID');
  for (const [kind,limit] of [['source',RUNPOD_SOURCE_BYTES],['wheelhouse',runpodInputLimits(plan).archive]]) {
    const input=staged[kind];
    if (!input || !H64.test(input.sha256||'') || !Number.isSafeInteger(input.size_bytes) ||
        input.size_bytes<1 || input.size_bytes>limit) throw new Error('RUNPOD_EXTERNAL_STAGE_INVALID');
    const row=await env.DB.prepare(`SELECT i.kind FROM ${runpodInputLimits(plan).inputs} i
      JOIN owner_runpod_execution_claims c ON c.plan_id=i.plan_id AND c.owner_id=i.owner_id
        AND c.plan_fingerprint=i.plan_fingerprint AND c.worker_fingerprint=i.worker_fingerprint
      JOIN training_plans p ON p.id=c.plan_id AND p.owner_id=c.owner_id AND p.fingerprint=c.plan_fingerprint
      JOIN owner_runpod_claim_credentials k ON k.plan_id=c.plan_id AND k.owner_id=c.owner_id
        AND k.plan_fingerprint=c.plan_fingerprint
      WHERE i.plan_id=? AND i.owner_id=? AND i.plan_fingerprint=? AND i.worker_fingerprint=?
        AND i.kind=? AND i.sha256=? AND i.size_bytes=? AND i.state='ready'
        AND c.owner_binding_sha256=? AND c.claimed_at IS NULL AND k.expires_at>?
        AND p.expires_at>p.dispatch_claimed_at AND p.dispatch_claimed_at<=? AND p.dispatch_claimed_at+1800>?
        AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL AND p.dispatch_rejection IS NULL
        AND p.cleanup_confirmed_at IS NULL AND p.provider_result_json IS NULL`)
      .bind(runId,owner,planFingerprint,envelope.plan_fingerprint,kind,input.sha256,input.size_bytes,
        envelope.plan.owner_binding_sha256,now,now,now).first();
    if (!row) return {state:'pending'};
  }
  return {state:'ready',envelope:{...envelope,staged_inputs:true}};
}
