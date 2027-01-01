import {prepaidPlan} from './owner_runpod_prepaid.js';
import {runpodComputeStopped} from './owner_runpod_workers.js';
import {canonicalJson} from './canonical_json.js';
import {runpodTerminalBinding,verifyOwnerRunpodResult} from './owner_runpod_result.js';
import {sha256Hex} from './sha256.js';
import {runpodInputLimits} from './owner_runpod_input_limits.js';
import {cleanupOwnerRunpodInputs} from './owner_runpod_input_cleanup.js';
import {createOwnerRunpodStatusReader,verifyOwnerRunpodEndpointAccess} from './owner_runpod_status_transport.js';
import {validateJobStatus} from './runpod_provider.js';
import {RUNPOD_WORKER_IDLE_TIMEOUT_SECONDS} from './runpod_execution_policy.js';

const interval=RUNPOD_WORKER_IDLE_TIMEOUT_SECONDS+1;
const terminalStates=['completed','failed','timed_out','cancelled'];
const hash=x=>typeof x==='string' && /^[0-9a-f]{64}$/.test(x);
const unknown={compute:'unknown',inputs:'pending',reason:'RUNPOD_RELEASE_UNVERIFIED'};

// Always join the accepted provider submission and all three stopped CPU
// stages. A free-standing endpoint snapshot never releases a dispatch lease.
const binding=`FROM training_plans p
  JOIN training_authorizations a ON (a.plan_id,a.owner_id,a.fingerprint)=(p.id,p.owner_id,p.fingerprint)
  JOIN owner_runpod_execution_claims c ON (c.plan_id,c.owner_id,c.plan_fingerprint)=(p.id,p.owner_id,p.fingerprint)
  JOIN owner_runpod_submissions s ON (s.plan_id,s.owner_id,s.plan_fingerprint,s.worker_fingerprint)
    =(p.id,p.owner_id,p.fingerprint,c.worker_fingerprint)
  JOIN owner_runpod_source_stages t ON (t.plan_id,t.owner_id,t.fingerprint)=(p.id,p.owner_id,p.fingerprint)
  JOIN owner_runpod_input_descriptions d ON (d.plan_id,d.owner_id,d.fingerprint)=(p.id,p.owner_id,p.fingerprint)
  JOIN owner_runpod_upload_stages u ON (u.plan_id,u.owner_id,u.fingerprint,u.worker_fingerprint)
    =(p.id,p.owner_id,p.fingerprint,c.worker_fingerprint)
  WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND p.dispatch_claimed_at IS NOT NULL
    AND p.dispatch_rejection IS NULL AND p.cancelled_at IS NULL AND p.cleanup_confirmed_at IS NULL
    AND a.authorized_by=p.owner_id AND a.consumed_at=p.dispatch_claimed_at
    AND a.authorized_at<=p.dispatch_claimed_at AND a.expires_at>p.dispatch_claimed_at
    AND a.provider='runpod_gpu' AND a.provider_resource_id=s.endpoint_id
    AND a.target_repository=json_extract(p.plan_json,'$.repository') AND a.target_sha=t.source_commit
    AND a.image_digest=json_extract(p.plan_json,'$.image_digest')
    AND c.owner_binding_sha256=? AND s.state='accepted' AND s.endpoint_id=?
    AND t.source_commit=json_extract(p.plan_json,'$.commit') AND t.sandbox_id=d.source_sandbox_id
    AND d.state='described' AND u.state='uploaded' AND t.sandbox_id<>d.sandbox_id
    AND d.sandbox_id<>u.sandbox_id AND t.sandbox_id<>u.sandbox_id
    AND t.observed_at>=p.dispatch_claimed_at AND d.described_at>=t.observed_at
    AND u.uploaded_at>=d.described_at AND s.created_at>=u.uploaded_at`;

async function loadContext(env,owner,runId,fp,now) {
  const endpoint=env.OWNER_RUNPOD_ENDPOINT_ID;
  if (!/^[A-Za-z0-9_-]{4,128}$/.test(endpoint||'') || !/^[a-f0-9]{32}$/.test(runId||'') ||
      !hash(fp) || typeof owner!=='string' || !owner || owner.length>256) return null;
  const keys=[runId,owner,fp,await sha256Hex(owner),endpoint];
  const row=await env.DB.prepare(`SELECT p.plan_json,p.provider_result_json,p.provider_observation_json,
    s.created_at,s.provider_job_id,c.worker_fingerprint,c.claimed_at,t.sandbox_id AS source,
    d.sandbox_id AS description,u.sandbox_id AS upload ${binding}`).bind(...keys).first();
  if (!row || !hash(row.worker_fingerprint) || !/^[A-Za-z0-9_-]{4,128}$/.test(row.provider_job_id||'') ||
      ![row.source,row.description,row.upload].every(x=>/^sb-[A-Za-z0-9]{8,128}$/.test(x)) ||
      !Number.isSafeInteger(row.created_at) || row.created_at>now ||
      await sha256Hex(JSON.stringify([owner,row.plan_json]))!==fp) return null;
  const plan=JSON.parse(row.plan_json);
  if (plan.provider!=='runpod_gpu' || plan.execution_kind!=='owner_selected_python' ||
      plan.provider_resource_id!==endpoint || plan.release_bound!==true ||
      (!prepaidPlan(plan) && (plan.provider_charge_hard_capped!==true || Object.hasOwn(plan.funding||{},'scope') ||
        plan.funding?.automatic_retries!==0))) return null;
  const result=JSON.parse(row.provider_result_json);
  const observation=JSON.parse(row.provider_observation_json) || {};
  const completed=result?.state==='completed_gpu_unverified';
  const terminal=completed ? 'completed' : observation.provider_terminal_state;
  if (!terminalStates.includes(terminal)) return null;
  if (completed) {
    if (result.exit_code!==0 || !hash(result.metrics?.sha256) || !Array.isArray(result.artifacts) ||
        !result.artifacts.length || !Number.isSafeInteger(row.claimed_at) || row.claimed_at>now) return null;
  } else if (terminal==='completed' && result?.state==='failed') {
    if (result.provider_terminal_state!=='completed' || result.failure_code!=='OWNER_RUNPOD_EXECUTION_FAILED' ||
        !Array.isArray(result.artifacts) || result.artifacts.length || !hash(observation.runpod_terminal_binding) ||
        !Number.isSafeInteger(row.claimed_at) || row.claimed_at>now) return null;
  } else if (terminal==='completed' || observation.state!=='cleanup_pending' ||
      (result && (result.provider_terminal_state!==terminal ||
        result.state!==(terminal==='cancelled'?'cancelled':'failed')))) return null;
  const bound=[...keys,row.provider_job_id,row.worker_fingerprint,row.source,row.description,row.upload,row.created_at];
  const seal=await sha256Hex(JSON.stringify([...bound,terminal]));
  return {row,plan,bound,endpoint,seal,terminal,observation};
}

// Compare and swap the exact observation. An older status read must not
// confirm a different job, a substituted worker, or an overwritten result.
async function record(db,ctx,observation,result,finishedAt=null) {
  const {row,bound,plan}=ctx;
  const tables=runpodInputLimits(plan);
  const cleaned=`AND (SELECT COUNT(*) FROM ${tables.inputs} i JOIN ${tables.cleanup} r
      ON (r.plan_id,r.owner_id,r.plan_fingerprint,r.worker_fingerprint,r.kind,r.sha256)=
        (i.plan_id,i.owner_id,i.plan_fingerprint,i.worker_fingerprint,i.kind,i.sha256)
      WHERE i.plan_id=p.id AND i.owner_id=p.owner_id AND i.plan_fingerprint=p.fingerprint
        AND i.worker_fingerprint=c.worker_fingerprint AND i.state='ready' AND r.state='confirmed'
        AND i.kind IN ('source','wheelhouse'))=2`;
  return db.prepare(`UPDATE training_plans
    SET provider_observation_json=?,provider_result_json=?,cleanup_confirmed_at=?
    WHERE id=? AND owner_id=? AND fingerprint=? AND plan_json=?
      AND provider_observation_json IS ? AND provider_result_json IS ? AND cleanup_confirmed_at IS NULL
      AND EXISTS(SELECT 1 ${binding}
        AND s.provider_job_id=? AND c.worker_fingerprint=? AND t.sandbox_id=? AND d.sandbox_id=?
        AND u.sandbox_id=? AND s.created_at=? ${finishedAt===null?'':cleaned}) RETURNING id`)
    .bind(observation,result,finishedAt,...bound.slice(0,3),row.plan_json,
      row.provider_observation_json,row.provider_result_json,...bound).first();
}

async function verifyTerminal(env,ctx,fetchImpl) {
  const read=createOwnerRunpodStatusReader(env,{fetchImpl,timeoutMs:8000});
  const job=ctx.row.provider_job_id;
  const status=validateJobStatus(await read(ctx.endpoint,job),job);
  if (status.status.toLowerCase()!==ctx.terminal) return false;
  if (ctx.terminal==='completed') {
    const [runId,owner,planFingerprint]=ctx.bound;
    const fresh=await verifyOwnerRunpodResult(env,{owner,runId,planFingerprint,job:status});
    if (canonicalJson(fresh)!==canonicalJson(JSON.parse(ctx.row.provider_result_json))) return false;
  }
  return true;
}

// Only a status request for an existing submission can reach this function.
// Two matching zero-running-worker snapshots span the idle timeout. A timeout,
// contradictory reading or a stale first sample cannot finish the proof.
export async function reconcileOwnerRunpodRelease(env,{owner,runId,planFingerprint,fetchImpl=fetch,clock=Date.now}) {
  if (env.OWNER_RUNPOD_STATUS_ENABLED!=='true') return unknown;
  try {
    const seconds=()=>Math.floor(clock()/1000);
    const start=seconds();
    const ctx=await loadContext(env,owner,runId,planFingerprint,start);
    if (!ctx) return unknown;
    const {row,observation:o,terminal,seal}=ctx;
    const result=row.provider_result_json ?? JSON.stringify({
      state:terminal==='cancelled'?'cancelled':'failed',execution_kind:'owner_selected_python',
      provider_terminal_state:terminal,gpu_used:null,
      ...(terminal==='cancelled'?{}:{failure_code:terminal==='timed_out'?'RUNPOD_TIMED_OUT':'RUNPOD_FAILED'})});
    const terminalBinding=await runpodTerminalBinding(owner,runId,planFingerprint,row.provider_job_id,
      row.worker_fingerprint,terminal,result);
    // A cancellation acknowledgement isn't a terminal GET. Historical results
    // without a binding need one exact re-read. Never accept a 404 as evidence.
    if (o.runpod_terminal_binding!==undefined) {
      if (!row.provider_result_json || o.runpod_terminal_binding!==terminalBinding ||
          o.provider_terminal_state!==terminal) return unknown;
    } else if (!await verifyTerminal(env,ctx,fetchImpl)) return unknown;
    const same=o.runpod_release_binding===seal && o.runpod_terminal_binding===terminalBinding;
    const prior=same && Number.isSafeInteger(o.empty_since) && o.empty_since>=row.created_at && o.empty_since<=start;
    const released=prior && Number.isSafeInteger(o.compute_released_at) &&
      o.compute_released_at>=o.empty_since+interval && o.compute_released_at<=o.empty_since+300 &&
      o.compute_released_at<=start;
    if (!released) {
      if (prior && start<o.empty_since+interval)
        return {...unknown,reason:'RUNPOD_IDLE_RECHECK',next_check_at:o.empty_since+interval};
      let queue;
      try {
        queue=await verifyOwnerRunpodEndpointAccess(env,{fetchImpl,timeoutMs:8000,observeQueue:true,observeWorkers:true});
      } catch { /* Reset the first sample, never the dispatch fence. */ }
      const now=seconds();
      if (!Number.isSafeInteger(now) || now<start || now-start>30) queue=undefined;
      const idle=runpodComputeStopped(queue);
      const receipt={state:'cleanup_pending',provider_terminal_state:terminal,observed_at:now,
        runpod_terminal_binding:terminalBinding};
      if (!idle) {
        if (prior || !o.runpod_terminal_binding) await record(env.DB,ctx,JSON.stringify(receipt),result);
        return queue?{...unknown,queue}:unknown;
      }
      const second=prior && now<=o.empty_since+300;
      const observed=JSON.stringify({...receipt,runpod_release_binding:seal,
        empty_since:second?o.empty_since:now,...(second?{compute_released_at:now}:{})});
      if (!await record(env.DB,ctx,observed,result)) return unknown;
      if (!second) return {...unknown,reason:'RUNPOD_IDLE_RECHECK',next_check_at:now+interval};
      row.provider_observation_json=observed;
      row.provider_result_json=result;
    }
    // CPU stage receipts and the compute receipt survive a lost R2 response.
    // R2 cleanup is scoped to the two temporary inputs, never to artifacts.
    const pending={compute:'confirmed',inputs:'pending',reason:'RUNPOD_INPUT_CLEANUP_PENDING'};
    try {
      const input=await cleanupOwnerRunpodInputs(env,{owner,runId,planFingerprint,now:seconds(),
        releaseObservation:row.provider_observation_json});
      if (input.state!=='confirmed' ||
          !await record(env.DB,ctx,row.provider_observation_json,row.provider_result_json,seconds())) return pending;
      return {compute:'confirmed',inputs:'confirmed'};
    } catch {return pending;}
  } catch {return unknown;}
}
