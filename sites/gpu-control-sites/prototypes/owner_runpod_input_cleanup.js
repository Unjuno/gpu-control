import { getOwnerRunpodInputStream,deleteOwnerRunpodInputObject } from '../worker/run_artifacts.js';

const H32=/^[a-f0-9]{32}$/;
const H64=/^[a-f0-9]{64}$/;

/** Trusted reconciler only: clean a provider-terminal run's own input object. */
export async function reconcileOwnerRunpodInputCleanup(env,{owner,runId,planFingerprint,kind,now}) {
  if (!env?.DB || typeof owner!=='string' || !owner || owner.length>256 || !H32.test(runId||'') ||
      !H64.test(planFingerprint||'') || !['source','wheelhouse'].includes(kind) ||
      !Number.isSafeInteger(now) || now<0) throw new Error('RUNPOD_INPUT_CLEANUP_INVALID');
  const row=await env.DB.prepare(`SELECT i.worker_fingerprint,i.sha256,i.size_bytes,i.state FROM owner_runpod_inputs i
    JOIN training_plans p ON p.id=i.plan_id AND p.owner_id=i.owner_id AND p.fingerprint=i.plan_fingerprint
    WHERE i.plan_id=? AND i.owner_id=? AND i.plan_fingerprint=? AND i.kind=? AND p.cleanup_confirmed_at IS NOT NULL
      AND (p.provider_result_json IS NOT NULL OR p.cancelled_at IS NOT NULL OR p.dispatch_rejection IS NOT NULL)
      AND json_valid(p.plan_json) AND json_extract(p.plan_json,'$.provider')='runpod_gpu'`)
    .bind(runId,owner,planFingerprint,kind).first();
  if (!row || !H64.test(row.worker_fingerprint||'') || !H64.test(row.sha256||'') ||
      !Number.isSafeInteger(row.size_bytes) || row.size_bytes<1) throw new Error('RUNPOD_INPUT_CLEANUP_NOT_READY');
  // An uploading writer might still complete after a delete. Do not claim
  // cleanup until its independent termination can be proved and recorded.
  if (row.state!=='ready') throw new Error('RUNPOD_INPUT_WRITER_STATE_UNCERTAIN');
  await env.DB.prepare(`INSERT INTO owner_runpod_input_cleanup
    (plan_id,kind,owner_id,plan_fingerprint,worker_fingerprint,sha256,state,observed_at)
    VALUES(?,?,?,?,?,?,'deleting',?) ON CONFLICT(plan_id,kind) DO NOTHING`)
    .bind(runId,kind,owner,planFingerprint,row.worker_fingerprint,row.sha256,now).run();
  const receipt=await env.DB.prepare(`SELECT state FROM owner_runpod_input_cleanup WHERE plan_id=? AND kind=?
    AND owner_id=? AND plan_fingerprint=? AND worker_fingerprint=? AND sha256=?`)
    .bind(runId,kind,owner,planFingerprint,row.worker_fingerprint,row.sha256).first();
  if (!receipt) throw new Error('RUNPOD_INPUT_CLEANUP_CONFLICT');
  const key=`runpod/inputs/${runId}/${row.worker_fingerprint}/${kind}/${row.sha256}`;
  let object=await getOwnerRunpodInputStream(env,key);
  if (object) {
    if (object.size!==row.size_bytes || object.customMetadata?.run_id!==runId ||
        object.customMetadata?.worker_fingerprint!==row.worker_fingerprint || object.customMetadata?.kind!==kind ||
        object.customMetadata?.sha256!==row.sha256) throw new Error('RUNPOD_INPUT_CLEANUP_MISMATCH');
    await object.body?.cancel?.();
    await deleteOwnerRunpodInputObject(env,key);
    object=await getOwnerRunpodInputStream(env,key);
    if (object) {await object.body?.cancel?.();throw new Error('RUNPOD_INPUT_CLEANUP_UNCERTAIN');}
  }
  const confirmed=await env.DB.prepare(`UPDATE owner_runpod_input_cleanup SET state='confirmed',observed_at=?
    WHERE plan_id=? AND kind=? AND owner_id=? AND plan_fingerprint=? AND worker_fingerprint=? AND sha256=?
    RETURNING plan_id`).bind(now,runId,kind,owner,planFingerprint,row.worker_fingerprint,row.sha256).first();
  if (!confirmed) throw new Error('RUNPOD_INPUT_CLEANUP_UNCERTAIN');
  return {state:'confirmed',kind};
}
