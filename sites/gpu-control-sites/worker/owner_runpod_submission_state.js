/** Read the owner's durable submission fence without revealing provider handles.
 * A sending record is ambiguous: a provider job may exist even if no receipt
 * was stored. Never treat this as permission to submit a replacement.
 */
export async function readOwnerRunpodSubmissionState(db,owner,runId,fingerprint) {
  if (typeof owner!=='string' || !owner || !/^[a-f0-9]{32}$/.test(runId||'') ||
      !/^[a-f0-9]{64}$/.test(fingerprint||'')) return null;
  try {
    const row=await db.prepare(`SELECT s.state FROM owner_runpod_submissions s
      JOIN training_plans p ON p.id=s.plan_id AND p.owner_id=s.owner_id AND p.fingerprint=s.plan_fingerprint
      WHERE s.plan_id=? AND s.owner_id=? AND s.plan_fingerprint=? AND json_valid(p.plan_json)
        AND json_extract(p.plan_json,'$.provider')='runpod_gpu'
        AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'`)
      .bind(runId,owner,fingerprint).first();
    return row?.state==='sending' ? 'uncertain' : row?.state==='accepted' ? 'accepted' : null;
  } catch {return null;}
}
