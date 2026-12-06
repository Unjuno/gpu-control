import { runpodNoJobReceipt } from "./runpod_cleanup_receipt.js";
import { runCleanupConfirmedAfterTerminal } from "./run_output_policy.js";
import { cancelledRunpodReservationReleaseStatement, releaseCancelledRunpodReservation } from "./provider_budget_policy.js";

export async function cancelLocalRun(env, owner, runId, { synchronizeRunpod }) {
  const selectRun = () => env.DB.prepare("SELECT id, state, cancel_requested, cleanup_state, failure_code, provider_phase FROM runs WHERE id = ? AND owner_id = ?")
    .bind(runId, owner).first();
  let row = await selectRun();
  if (!row) {
    const now = Math.floor(Date.now() / 1000);
    const plan = await env.DB.prepare("SELECT provider FROM plans WHERE id=? AND owner_id=? AND state='prepared'")
      .bind(runId, owner).first();
    const cleanupReceipt = plan?.provider === "runpod_gpu" ? JSON.stringify(runpodNoJobReceipt("not_submitted", now)) : null;
    // Reserve the plan ID as a terminal run before expiring the plan. Submit
    // paths only transition prepared plans to queued, so this conditional
    // insert arbitrates cancel-vs-submit without claiming an active run was
    // stopped. D1 batch keeps the tombstone and plan transition together.
    await env.DB.batch([
      env.DB.prepare(`INSERT INTO runs
        (id, owner_id, plan_id, state, cleanup_state, failure_code, cleanup_receipt_json, created_at, updated_at)
        SELECT id, owner_id, id, 'cancelled', 'confirmed', 'caller_cancelled_before_submit', ?, ?, ?
        FROM plans WHERE id=? AND owner_id=? AND state='prepared'
        ON CONFLICT(id) DO NOTHING`).bind(cleanupReceipt, now, now, runId, owner),
      env.DB.prepare(`UPDATE plans SET state='expired'
        WHERE id=? AND owner_id=? AND state='prepared'
          AND EXISTS (SELECT 1 FROM runs r WHERE r.id=plans.id AND r.owner_id=plans.owner_id
            AND r.state='cancelled' AND r.cleanup_state='confirmed'
            AND r.failure_code='caller_cancelled_before_submit')`).bind(runId, owner),
      cancelledRunpodReservationReleaseStatement(env.DB, { runId, ownerId: owner }),
    ]);
    row = await selectRun();
    if (row) {
      if (row.failure_code === "caller_cancelled_before_submit") {
        await releaseCancelledRunpodReservation(env.DB, { runId, ownerId: owner });
        return {
          schema_version: 2, status: "ok",
          human_summary: "Prepared experiment cancelled before provider submission; no compute was allocated.",
          machine_state: { run_id: row.id, state: row.state, cancellation_requested: false,
            provider_resource_created: false, cleanup_state: row.cleanup_state },
          next_allowed_actions: [], blocking_reason: null,
        };
      }
    } else throw new Error("RUN_NOT_FOUND");
  }
  if (row.state === "cancelled" && row.cleanup_state === "confirmed" &&
      row.failure_code === "caller_cancelled_before_submit") {
    await releaseCancelledRunpodReservation(env.DB, { runId, ownerId: owner });
    return {
      schema_version: 2, status: "ok",
      human_summary: "Prepared experiment was already cancelled before provider submission; no compute was allocated.",
      machine_state: { run_id: row.id, state: row.state, cancellation_requested: false,
        provider_resource_created: false, cleanup_state: row.cleanup_state },
      next_allowed_actions: [], blocking_reason: null,
    };
  }
  let cancelProvider = null;
  try {
    cancelProvider = await env.DB.prepare(`SELECT p.provider FROM plans p JOIN runs r ON r.plan_id=p.id
      WHERE r.id=? AND r.owner_id=?`).bind(runId, owner).first();
  } catch {}
  if (cancelProvider?.provider === "runpod_gpu" && row.state === "cancelled" && row.cleanup_state === "confirmed") {
    await releaseCancelledRunpodReservation(env.DB, { runId, ownerId: owner });
    if (["caller_cancelled_before_submit", "caller_cancelled_before_start"].includes(row.failure_code)) {
      return { schema_version: 2, status: "ok", human_summary: "RunPod run was cancelled before provider allocation; cleanup is confirmed.",
        machine_state: { run_id: row.id, state: row.state, provider_phase: row.provider_phase,
          cancellation_requested: false, provider_resource_created: false, cleanup_state: row.cleanup_state },
        next_allowed_actions: ["experiment_status"], blocking_reason: null };
    }
  }
  if (cancelProvider?.provider === "runpod_gpu") {
    if (row.state === "queued") {
      const now = Math.floor(Date.now() / 1000);
      const receipt = JSON.stringify(runpodNoJobReceipt("not_submitted", now));
      await env.DB.batch([
        env.DB.prepare(`UPDATE runs SET state='cancelled', provider_phase='terminal',
            failure_code='caller_cancelled_before_start', cleanup_state='confirmed',
            cleanup_receipt_json=?, updated_at=?
          WHERE id=? AND owner_id=? AND state='queued'
          RETURNING id`).bind(receipt, now, runId, owner),
        env.DB.prepare(`UPDATE plans SET state='expired'
          WHERE id=? AND owner_id=? AND state='queued'
            AND EXISTS (SELECT 1 FROM runs r WHERE r.id=plans.id AND r.owner_id=plans.owner_id
              AND r.state='cancelled' AND r.cleanup_state='confirmed'
              AND r.failure_code='caller_cancelled_before_start')`).bind(runId, owner),
        cancelledRunpodReservationReleaseStatement(env.DB, { runId, ownerId: owner }),
      ]);
      row = await selectRun();
      if (!row) throw new Error("RUN_NOT_FOUND");
      if (row.state === "cancelled" && row.failure_code === "caller_cancelled_before_start") return {
        schema_version: 2, status: "ok",
        human_summary: "RunPod experiment cancelled while queued, before provider submission; no Pod was created.",
        machine_state: { run_id: row.id, state: row.state, provider_phase: row.provider_phase,
          cancellation_requested: false, provider_resource_created: false, cleanup_state: row.cleanup_state },
        next_allowed_actions: ["experiment_status"], blocking_reason: null,
      };
    }
    if (row.state === "running" && row.cancel_requested !== 1) {
      const requested = await env.DB.prepare(`UPDATE runs SET cancel_requested=1, updated_at=?
        WHERE id=? AND owner_id=? AND state='running' AND cancel_requested=0 RETURNING id, state, cancel_requested`)
        .bind(Math.floor(Date.now() / 1000), runId, owner).first();
      if (requested) row = requested;
      else row = await selectRun();
      if (!row) throw new Error("RUN_NOT_FOUND");
    }
    let runpod;
    try { runpod = await synchronizeRunpod(env, owner, runId, { cancel: true }); }
    catch (error) {
      if (error?.message !== "RUNPOD_ACCOUNT_LEASE_MISSING") throw error;
      row = await selectRun();
      if (!row || row.state !== "running" || row.cancel_requested !== 1) throw error;
      return { schema_version: 2, status: "pending",
        human_summary: "RunPod cancellation was recorded before provider submission finished; check the same run for cleanup confirmation.",
        machine_state: { run_id: row.id, state: row.state, provider_phase: row.provider_phase,
          cancellation_requested: true, provider_resource_created: "unknown", cleanup_state: row.cleanup_state },
        next_allowed_actions: ["experiment_status"], blocking_reason: null };
    }
    if (!runpod) throw new Error("RUN_NOT_FOUND");
    const cleanupConfirmed = runCleanupConfirmedAfterTerminal(runpod);
    return { schema_version: 2, status: cleanupConfirmed ? "ok" : "pending",
      human_summary: cleanupConfirmed
        ? "Runpod reached a terminal state and cleanup was confirmed."
        : "Runpod cancellation is not yet confirmed. The same run remains active or uncertain; check its status for provider receipt recovery and cleanup.",
      machine_state: { run_id: runpod?.id || runId, state: runpod?.provider_phase === "uncertain" ? "uncertain" : runpod?.state,
        provider_phase: runpod?.provider_phase || "uncertain",
        cancellation_requested: runpod?.cancel_requested === 1 || runpod?.state === "cancelled",
        provider_resource_created: runpod?.provider_job_id ? true : "unknown",
        cleanup_state: runpod?.cleanup_state || "unknown" },
      next_allowed_actions: ["experiment_status"], blocking_reason: null };
  }
  const now = Math.floor(Date.now() / 1000);
  if (row.state === "queued") {
    const cancelled = await env.DB.prepare(`UPDATE runs SET state='cancelled', failure_code='caller_cancelled_before_start',
        cleanup_state='confirmed', updated_at=? WHERE id=? AND owner_id=? AND state='queued' RETURNING id, state, cleanup_state`)
      .bind(now, runId, owner).first();
    if (cancelled) return { schema_version: 2, status: "ok", human_summary: "Queued experiment cancelled before Runner start.",
      machine_state: { run_id: cancelled.id, state: cancelled.state, cleanup_state: cancelled.cleanup_state, cancellation_requested: false },
      next_allowed_actions: ["experiment_status"], blocking_reason: null };
    row = await selectRun();
    if (!row) throw new Error("RUN_NOT_FOUND");
  }
  if (row.state === "running" && row.cancel_requested !== 1) {
    const requested = await env.DB.prepare(`UPDATE runs SET cancel_requested=1, updated_at=?
        WHERE id=? AND owner_id=? AND state='running' AND cancel_requested=0 RETURNING id, state, cancel_requested`)
      .bind(now, runId, owner).first();
    if (requested) row = requested;
    else row = await selectRun();
    if (!row) throw new Error("RUN_NOT_FOUND");
  }
  if (row.state === "running" && row.cancel_requested === 1) {
    return { schema_version: 2, status: "pending", human_summary: "Cancellation requested; Modal will stop and clean up the workload.",
      machine_state: { run_id: row.id, state: row.state, cancellation_requested: true, cleanup_state: row.cleanup_state },
      next_allowed_actions: ["experiment_status"], blocking_reason: null };
  }
  return { schema_version: 2, status: "ok", human_summary: "Run is already terminal; no cancellation was needed.",
    machine_state: { run_id: row.id, state: row.state, cancellation_requested: false, cleanup_state: row.cleanup_state },
    next_allowed_actions: ["experiment_status"], blocking_reason: null };
}
