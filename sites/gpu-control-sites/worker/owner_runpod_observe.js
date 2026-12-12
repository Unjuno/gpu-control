import { validateJobStatus } from './runpod_provider.js';

/** Read one owner's existing submission. Never creates, cancels, or retries a job.
 * A provider terminal response does not independently establish GPU cleanup.
 */
export async function observeOwnerRunpodSubmission(db,{owner,runId,planFingerprint,getStatus}) {
  if (typeof owner!=='string' || !owner || owner.length>256 || !/^[a-f0-9]{32}$/.test(runId||'') ||
      !/^[a-f0-9]{64}$/.test(planFingerprint||'') || typeof getStatus!=='function')
    throw new Error('RUNPOD_OBSERVATION_INVALID');
  const row=await db.prepare(`SELECT s.state,s.endpoint_id,s.provider_job_id FROM owner_runpod_submissions s
    JOIN training_plans p ON p.id=s.plan_id AND p.owner_id=s.owner_id AND p.fingerprint=s.plan_fingerprint
    WHERE s.owner_id=? AND s.plan_id=? AND s.plan_fingerprint=? AND json_valid(p.plan_json)
      AND json_extract(p.plan_json,'$.provider')='runpod_gpu'
      AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
      AND json_extract(p.plan_json,'$.provider_resource_id')=s.endpoint_id`)
    .bind(owner,runId,planFingerprint).first();
  if (!row) return {state:'not_found'};
  if (row.state!=='accepted' || !/^[A-Za-z0-9_-]{4,128}$/.test(row.endpoint_id||'') ||
      !/^[A-Za-z0-9_-]{4,128}$/.test(row.provider_job_id||''))
    return {state:'uncertain',cleanup_state:'unknown'};
  try {
    const status=validateJobStatus(await getStatus(row.endpoint_id,row.provider_job_id),row.provider_job_id).status;
    if (status==='IN_QUEUE') return {state:'queued',cleanup_state:'unknown'};
    if (status==='IN_PROGRESS') return {state:'running',cleanup_state:'unknown'};
    return {state:'cleanup_pending',provider_terminal_state:status.toLowerCase(),cleanup_state:'unknown'};
  } catch {return {state:'uncertain',cleanup_state:'unknown'};}
}

/** Cancel only a durable, owner-bound provider job after recording intent. */
export async function cancelOwnerRunpodSubmission(db,{owner,runId,planFingerprint,cancelJob}) {
  if (typeof owner!=='string' || !owner || owner.length>256 || !/^[a-f0-9]{32}$/.test(runId||'') ||
      !/^[a-f0-9]{64}$/.test(planFingerprint||'') || typeof cancelJob!=='function')
    throw new Error('RUNPOD_CANCELLATION_INVALID');
  const row=await db.prepare(`SELECT s.state,s.endpoint_id,s.provider_job_id FROM owner_runpod_submissions s
    JOIN training_plans p ON p.id=s.plan_id AND p.owner_id=s.owner_id AND p.fingerprint=s.plan_fingerprint
    WHERE s.owner_id=? AND s.plan_id=? AND s.plan_fingerprint=? AND p.cancel_requested_at IS NOT NULL
      AND p.cleanup_confirmed_at IS NULL AND p.provider_result_json IS NULL AND json_valid(p.plan_json)
      AND json_extract(p.plan_json,'$.provider')='runpod_gpu'
      AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
      AND json_extract(p.plan_json,'$.provider_resource_id')=s.endpoint_id`)
    .bind(owner,runId,planFingerprint).first();
  if (!row || row.state!=='accepted' || !/^[A-Za-z0-9_-]{4,128}$/.test(row.endpoint_id||'') ||
      !/^[A-Za-z0-9_-]{4,128}$/.test(row.provider_job_id||''))
    return {state:'uncertain',cleanup_state:'unknown'};
  try {
    const result=validateJobStatus(await cancelJob(row.endpoint_id,row.provider_job_id),row.provider_job_id);
    return result.status==='CANCELLED' ? {state:'cleanup_pending',provider_terminal_state:'cancelled',cleanup_state:'unknown'}
      : {state:'uncertain',cleanup_state:'unknown'};
  } catch {return {state:'uncertain',cleanup_state:'unknown'};}
}
