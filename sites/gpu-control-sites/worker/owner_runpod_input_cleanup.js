import {runpodInputLimits,RUNPOD_SOURCE_BYTES} from './owner_runpod_input_limits.js';
import { RUNPOD_WORKER_IDLE_TIMEOUT_SECONDS } from './runpod_execution_policy.js';
import { sha256Hex } from './sha256.js';
import { deleteOwnerRunpodInputObject } from './run_artifacts.js';

const h64=value=>typeof value==='string' && /^[a-f0-9]{64}$/.test(value);

/** Reclaim only staged inputs after an exact terminal result and compute release.
 * This says nothing about the provider's GPU/container or result artifacts.
 * An interrupted deletion is reconciled by checking the same immutable key.
 */
export async function cleanupOwnerRunpodInputs(env,{owner,runId,planFingerprint,now,releaseObservation}) {
  if (!env?.DB || typeof env?.BUCKET?.head!=='function' || typeof env?.BUCKET?.delete!=='function' ||
      typeof owner!=='string' || !owner || owner.length>256 || !/^[a-f0-9]{32}$/.test(runId||'') ||
      !h64(planFingerprint) || !Number.isSafeInteger(now) || now<0) throw new Error('RUNPOD_INPUT_CLEANUP_INVALID');
  let proof;
  try {proof=JSON.parse(releaseObservation);} catch {return {state:'pending'};}
  const states={completed:'completed_gpu_unverified',failed:'failed',timed_out:'failed',cancelled:'cancelled'};
  const terminal=proof?.provider_terminal_state;
  if (proof?.state!=='cleanup_pending' || !Object.hasOwn(states,terminal) ||
      !h64(proof.runpod_release_binding) || !h64(proof.runpod_terminal_binding) ||
      !Number.isSafeInteger(proof.empty_since) || proof.empty_since<0 ||
      !Number.isSafeInteger(proof.compute_released_at) || proof.compute_released_at>now ||
      proof.compute_released_at<=proof.empty_since+RUNPOD_WORKER_IDLE_TIMEOUT_SECONDS ||
      proof.compute_released_at>proof.empty_since+300) return {state:'pending'};
  const resultMatches=`(json_extract(p.provider_result_json,'$.state')=? OR
        (?='completed' AND json_extract(p.provider_result_json,'$.state')='failed'
          AND json_extract(p.provider_result_json,'$.provider_terminal_state')='completed'
          AND json_extract(p.provider_result_json,'$.failure_code')='OWNER_RUNPOD_EXECUTION_FAILED'
          AND NOT EXISTS(SELECT 1 FROM owner_runpod_artifacts a WHERE a.plan_id=p.id)))`;
  const plan=await env.DB.prepare(`SELECT p.plan_json,c.worker_fingerprint FROM training_plans p
    JOIN owner_runpod_execution_claims c ON c.plan_id=p.id AND c.owner_id=p.owner_id AND c.plan_fingerprint=p.fingerprint
    JOIN owner_runpod_upload_stages u ON u.plan_id=p.id AND u.owner_id=p.owner_id AND u.fingerprint=p.fingerprint
      AND u.worker_fingerprint=c.worker_fingerprint
    WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND p.dispatch_claimed_at IS NOT NULL
      AND p.provider_observation_json=? AND json_valid(p.provider_result_json)
      AND ${resultMatches}
      AND ((?='completed' AND c.claimed_at IS NOT NULL)
        OR (?<>'completed' AND json_extract(p.provider_result_json,'$.provider_terminal_state')=?))
      AND p.dispatch_claimed_at<=? AND u.state='uploaded'
      AND u.sandbox_id IS NOT NULL AND json_valid(p.plan_json)
      AND json_extract(p.plan_json,'$.provider')='runpod_gpu'
      AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'`)
    .bind(runId,owner,planFingerprint,releaseObservation,states[terminal],terminal,terminal,terminal,terminal,proof.empty_since).first();
  if (!plan || typeof plan.plan_json!=='string' || await sha256Hex(JSON.stringify([owner,plan.plan_json]))!==planFingerprint ||
      !h64(plan.worker_fingerprint)) return {state:'pending'};
  const tables=runpodInputLimits(JSON.parse(plan.plan_json));
  const result=await env.DB.prepare(`SELECT kind,sha256,size_bytes,state FROM ${tables.inputs}
    WHERE plan_id=? AND owner_id=? AND plan_fingerprint=? AND worker_fingerprint=? LIMIT 3`)
    .bind(runId,owner,planFingerprint,plan.worker_fingerprint).all();
  const rows=result?.results;
  if (!Array.isArray(rows) || rows.length!==2 || new Set(rows.map(x=>x.kind)).size!==2 ||
      rows.some(x=>!['source','wheelhouse'].includes(x.kind) || x.state!=='ready' || !h64(x.sha256) ||
        !Number.isSafeInteger(x.size_bytes) || x.size_bytes<1 || x.size_bytes>(x.kind==='source'?RUNPOD_SOURCE_BYTES:tables.archive))) return {state:'pending'};
  for (const row of rows) {
    const receipt=await env.DB.prepare(`INSERT INTO ${tables.cleanup}
      (plan_id,kind,owner_id,plan_fingerprint,worker_fingerprint,sha256,state,observed_at)
      SELECT i.plan_id,i.kind,i.owner_id,i.plan_fingerprint,i.worker_fingerprint,i.sha256,'deleting',?
      FROM ${tables.inputs} i JOIN training_plans p ON p.id=i.plan_id AND p.owner_id=i.owner_id AND p.fingerprint=i.plan_fingerprint
      JOIN owner_runpod_upload_stages u ON u.plan_id=p.id AND u.owner_id=p.owner_id AND u.fingerprint=p.fingerprint
        AND u.worker_fingerprint=i.worker_fingerprint
      WHERE i.plan_id=? AND i.owner_id=? AND i.plan_fingerprint=? AND i.worker_fingerprint=? AND i.kind=?
        AND i.sha256=? AND i.state='ready' AND json_valid(p.provider_result_json)
        AND p.provider_observation_json=? AND ${resultMatches} AND u.state='uploaded'
      ON CONFLICT(plan_id,kind) DO NOTHING RETURNING state`)
      .bind(now,runId,owner,planFingerprint,plan.worker_fingerprint,row.kind,row.sha256,releaseObservation,states[terminal],terminal).first();
    // An interrupted attempt can resume only while the exact release proof
    // and the two input bindings are still current.
    const saved=receipt || await env.DB.prepare(`SELECT r.state FROM ${tables.cleanup} r
      JOIN training_plans p ON (p.id,p.owner_id,p.fingerprint)=(r.plan_id,r.owner_id,r.plan_fingerprint)
      JOIN ${tables.inputs} i ON (i.plan_id,i.kind,i.owner_id,i.plan_fingerprint,i.worker_fingerprint,i.sha256)
        =(r.plan_id,r.kind,r.owner_id,r.plan_fingerprint,r.worker_fingerprint,r.sha256)
      WHERE r.plan_id=? AND r.kind=? AND r.owner_id=? AND r.plan_fingerprint=? AND r.worker_fingerprint=? AND r.sha256=?
        AND i.state='ready' AND i.size_bytes=? AND p.provider_observation_json=?
        AND ${resultMatches}`)
      .bind(runId,row.kind,owner,planFingerprint,plan.worker_fingerprint,row.sha256,
        row.size_bytes,releaseObservation,states[terminal],terminal).first();
    if (!saved || !['deleting','confirmed'].includes(saved.state)) return {state:'pending'};
    const key=`runpod/inputs/${runId}/${plan.worker_fingerprint}/${row.kind}/${row.sha256}`;
    const existing=await env.BUCKET.head(key);
    if (saved.state==='confirmed') {
      if (existing!==null) return {state:'pending'};
      continue;
    }
    if (existing!==null) {
      if (!existing) return {state:'pending'};
      if (existing.size!==row.size_bytes || existing.customMetadata?.run_id!==runId ||
          existing.customMetadata?.worker_fingerprint!==plan.worker_fingerprint ||
          existing.customMetadata?.kind!==row.kind || existing.customMetadata?.sha256!==row.sha256) return {state:'pending'};
      await deleteOwnerRunpodInputObject(env,key);
      if ((await env.BUCKET.head(key))!==null) return {state:'pending'};
    }
    const confirmed=await env.DB.prepare(`UPDATE ${tables.cleanup} SET state='confirmed',observed_at=?
      WHERE plan_id=? AND kind=? AND owner_id=? AND plan_fingerprint=? AND worker_fingerprint=? AND sha256=?
        AND state='deleting' RETURNING state`).bind(now,runId,row.kind,owner,planFingerprint,plan.worker_fingerprint,row.sha256).first();
    if (!confirmed) return {state:'pending'};
  }
  return {state:'confirmed'};
}
