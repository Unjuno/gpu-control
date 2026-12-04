/** Persist the single-workspace Modal GPU lease transitions in one owner. */
export async function reserveModalGpuLease(env, { runId, fingerprint, now }) {
  const inserted = await env.DB.prepare(`INSERT OR IGNORE INTO modal_gpu_active_lease
      (scope, run_id, plan_fingerprint, state, acquired_at, updated_at)
    VALUES ('workspace', ?, ?, 'submitting', ?, ?)`)
    .bind(runId, fingerprint, now, now).run();
  const lease = await env.DB.prepare(`SELECT run_id, plan_fingerprint, state
    FROM modal_gpu_active_lease WHERE scope='workspace'`).first();
  return inserted?.meta?.changes === 1 ||
    (lease?.run_id === runId && lease?.plan_fingerprint === fingerprint &&
      ["submitting", "active", "cancel_pending"].includes(lease?.state));
}

export async function activateModalGpuLease(env, { runId, fingerprint, now }) {
  return env.DB.prepare(`UPDATE modal_gpu_active_lease SET state='active', updated_at=?
    WHERE scope='workspace' AND run_id=? AND plan_fingerprint=? AND state='submitting'`)
    .bind(now, runId, fingerprint).run();
}

export async function releaseSubmittingModalGpuLease(env, { runId, fingerprint }) {
  return env.DB.prepare(`DELETE FROM modal_gpu_active_lease WHERE scope='workspace'
    AND run_id=? AND plan_fingerprint=? AND state='submitting'`)
    .bind(runId, fingerprint).run();
}

export async function markModalGpuLeaseCancelPending(env, { runId, fingerprint, now }) {
  return env.DB.prepare(`UPDATE modal_gpu_active_lease SET state='cancel_pending', updated_at=?
    WHERE scope='workspace' AND run_id=? AND plan_fingerprint=? AND state IN ('submitting','active')`)
    .bind(now, runId, fingerprint).run();
}

export async function releaseCleanModalGpuLease(env, { runId, fingerprint }) {
  return env.DB.prepare(`DELETE FROM modal_gpu_active_lease
    WHERE scope='workspace' AND run_id=? AND plan_fingerprint=?`)
    .bind(runId, fingerprint).run();
}
