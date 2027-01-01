const MAX_RUN_LABEL_LENGTH = 80;

export function validRunLabel(value) {
  return typeof value === "string" && value.length >= 1 && value.length <= MAX_RUN_LABEL_LENGTH &&
    value.trim() === value && !/[\u0000-\u001f\u007f]/.test(value);
}

/** Persist a display-only label once for an owner/run pair. */
export async function persistRunLabel(db, owner, runId, label, now = Math.floor(Date.now() / 1000)) {
  if (typeof runId !== "string" || !/^[0-9a-f]{32}$/.test(runId)) throw new Error("RUN_CONTEXT_INVALID");
  const existing = await db.prepare(`SELECT label FROM experiment_run_context
    WHERE owner_id=? AND run_id=?`).bind(owner, runId).first();
  if (existing) {
    if (label !== undefined && label !== existing.label) throw new Error("RUN_LABEL_CONFLICT");
    return existing.label;
  }
  if (label === undefined) return null;
  if (!validRunLabel(label)) throw new Error("RUN_LABEL_INVALID");
  await db.prepare(`INSERT OR IGNORE INTO experiment_run_context (owner_id, run_id, label, created_at)
    VALUES (?, ?, ?, ?)`).bind(owner, runId, label, now).run();
  const persisted = await db.prepare(`SELECT label FROM experiment_run_context
    WHERE owner_id=? AND run_id=?`).bind(owner, runId).first();
  if (!persisted || persisted.label !== label) throw new Error("RUN_LABEL_CONFLICT");
  return persisted.label;
}

/** Add owner-scoped labels to run details and lists without exposing other owners' metadata. */
export async function attachRunLabels(db, owner, response, requestedRunId = null) {
  const hasMachineState = response?.machine_state && typeof response.machine_state === "object" &&
    !Array.isArray(response.machine_state);
  const state = hasMachineState ? response.machine_state : response;
  if (!state || typeof state !== "object" || Array.isArray(state)) return response;
  const groups = ["experiments", "runs", "prepared_plans", "expired_unsent_plans"].filter((key) => Array.isArray(state[key]));
  const ids = new Set(groups.flatMap((key) => state[key]
    .map((run) => run?.run_id).filter((id) => typeof id === "string" && /^[0-9a-f]{32}$/.test(id))));
  const detailId = requestedRunId || state.run_id;
  if (typeof detailId === "string" && /^[0-9a-f]{32}$/.test(detailId)) ids.add(detailId);
  if (!ids.size) return response;
  let rows;
  try {
    const placeholders = [...ids].map(() => "?").join(",");
    const statement = db.prepare(`SELECT run_id, label FROM experiment_run_context
      WHERE owner_id=? AND run_id IN (${placeholders})`).bind(owner, ...ids);
    // Some legacy and test database adapters support `.first()` but not D1's `.all()`.
    if (typeof statement.all !== "function") return response;
    ({ results: rows = [] } = await statement.all());
  } catch {
    // Labels are presentation metadata; a storage hiccup must not break run reads.
    return response;
  }
  const labels = new Map(rows.map((row) => [row.run_id, row.label]));
  const machineState = { ...state };
  for (const key of groups) machineState[key] = state[key].map((run) => {
    const label = labels.get(run?.run_id);
    return label ? { ...run, run_label: label } : run;
  });
  const label = detailId ? labels.get(detailId) : null;
  if (label) machineState.run_label = label;
  return hasMachineState ? { ...response, machine_state: machineState } : machineState;
}
