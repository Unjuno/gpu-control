import {runpodInputLimits,RUNPOD_SOURCE_BYTES} from './owner_runpod_input_limits.js';
import { sha256Hex } from './sha256.js';
import { deleteOwnerRunpodInputObject } from './run_artifacts.js';

const h64=value=>typeof value==='string' && /^[a-f0-9]{64}$/.test(value);

/** Reclaim only temporary inputs for a verified result and a stopped uploader.
 * This says nothing about the provider's GPU/container or result artifacts.
 * An interrupted deletion is reconciled by checking the same immutable key.
 */
export async function cleanupOwnerRunpodInputs(env,{owner,runId,planFingerprint,now}) {
  if (!env?.DB || typeof env?.BUCKET?.head!=='function' || typeof env?.BUCKET?.delete!=='function' ||
      typeof owner!=='string' || !owner || owner.length>256 || !/^[a-f0-9]{32}$/.test(runId||'') ||
      !h64(planFingerprint) || !Number.isSafeInteger(now) || now<0) throw new Error('RUNPOD_INPUT_CLEANUP_INVALID');
  const plan=await env.DB.prepare(`SELECT p.plan_json,c.worker_fingerprint FROM training_plans p
    JOIN owner_runpod_execution_claims c ON c.plan_id=p.id AND c.owner_id=p.owner_id AND c.plan_fingerprint=p.fingerprint
    JOIN owner_runpod_upload_stages u ON u.plan_id=p.id AND u.owner_id=p.owner_id AND u.fingerprint=p.fingerprint
      AND u.worker_fingerprint=c.worker_fingerprint
    WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND p.dispatch_claimed_at IS NOT NULL
      AND json_valid(p.provider_result_json) AND json_extract(p.provider_result_json,'$.state')='completed_gpu_unverified'
      AND c.claimed_at IS NOT NULL AND u.state='uploaded'
      AND u.sandbox_id IS NOT NULL AND json_valid(p.plan_json)
      AND json_extract(p.plan_json,'$.provider')='runpod_gpu'
      AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'`)
    .bind(runId,owner,planFingerprint).first();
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
        AND json_extract(p.provider_result_json,'$.state')='completed_gpu_unverified' AND u.state='uploaded'
      ON CONFLICT(plan_id,kind) DO NOTHING RETURNING state`)
      .bind(now,runId,owner,planFingerprint,plan.worker_fingerprint,row.kind,row.sha256).first();
    const saved=receipt || await env.DB.prepare(`SELECT state FROM ${tables.cleanup} WHERE plan_id=? AND kind=?
      AND owner_id=? AND plan_fingerprint=? AND worker_fingerprint=? AND sha256=?`)
      .bind(runId,row.kind,owner,planFingerprint,plan.worker_fingerprint,row.sha256).first();
    if (!saved || !['deleting','confirmed'].includes(saved.state)) return {state:'pending'};
    if (saved.state==='confirmed') continue;
    const key=`runpod/inputs/${runId}/${plan.worker_fingerprint}/${row.kind}/${row.sha256}`;
    const existing=await env.BUCKET.head(key);
    if (existing) {
      if (existing.size!==row.size_bytes || existing.customMetadata?.run_id!==runId ||
          existing.customMetadata?.worker_fingerprint!==plan.worker_fingerprint ||
          existing.customMetadata?.kind!==row.kind || existing.customMetadata?.sha256!==row.sha256) return {state:'pending'};
      await deleteOwnerRunpodInputObject(env,key);
      if (await env.BUCKET.head(key)) return {state:'pending'};
    }
    const confirmed=await env.DB.prepare(`UPDATE ${tables.cleanup} SET state='confirmed',observed_at=?
      WHERE plan_id=? AND kind=? AND owner_id=? AND plan_fingerprint=? AND worker_fingerprint=? AND sha256=?
        AND state='deleting' RETURNING state`).bind(now,runId,row.kind,owner,planFingerprint,plan.worker_fingerprint,row.sha256).first();
    if (!confirmed) return {state:'pending'};
  }
  return {state:'confirmed'};
}
