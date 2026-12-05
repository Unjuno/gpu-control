import assert from "node:assert/strict";
import test from "node:test";
import { createTrainingPlanFixture } from "../test-support/training_plan_fixture.js";
import { loadApprovedTrainingPlan, trainingPlanState } from "./training_plan_state.js";
import { persistTrainingObservation, persistTrainingTerminalResult } from "./training_provider_observations.js";

test("training status advertises cancellation only in canonical cancellable states", async () => {
  for (const [index, state] of ["staging", "running", "cancel_requested"].entries()) {
    const runId = String(index + 1).repeat(32);
    const fingerprint = "b".repeat(64);
    const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
      plan: { execution_kind: "owner_selected_python" }, expiresAt: 1000 });
    try {
      assert.equal(await persistTrainingObservation(DB, "owner", runId, fingerprint,
        { state, cleanup_state: "pending" }, 10), true);
      const status = await trainingPlanState({ DB }, "owner", runId);
      assert.deepEqual(status.next_allowed_actions,
        state === "cancel_requested" ? ["training_status"] : ["training_status", "training_cancel"]);
    } finally { db.close(); }
  }
});

test("terminal provider result is owner/fingerprint bound, write-once, and size bounded", async () => {
  const runId = "a".repeat(32);
  const fingerprint = "b".repeat(64);
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { repository: "owner/project", commit: "c".repeat(40) }, expiresAt: 1000 });
  try {
    const result = { state: "succeeded", cleanup: "confirmed", gpu_used: true, exit_code: 0,
      checkpoint: { filename: "checkpoint.pt", size_bytes: 5, sha256: "d".repeat(64) },
      metrics: { filename: "metrics.json", size_bytes: 2, sha256: "e".repeat(64), values: { loss: 0.5 } },
      artifacts: [] };
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { ...result, cleanup: "pending" }, 10), true);
    const pending = db.prepare("SELECT provider_observation_json,provider_result_json,cleanup_confirmed_at FROM training_plans WHERE id=?")
      .get(runId);
    const expectedObservation = { ...result, cleanup_state: "pending" };
    delete expectedObservation.cleanup;
    assert.deepEqual(JSON.parse(pending.provider_observation_json), expectedObservation);
    assert.equal(pending.provider_result_json, null);
    assert.equal(pending.cleanup_confirmed_at, null);
    assert.equal(await persistTrainingTerminalResult(DB, "other-owner", runId, fingerprint, result, 10), false);
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, "e".repeat(64), result, 10), false);
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { ...result, output: "x".repeat(8193) }, 10), false);
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint, result, 10), true);
    const stored = db.prepare("SELECT provider_result_json,cleanup_confirmed_at FROM training_plans WHERE id=?")
      .get(runId);
    assert.deepEqual(JSON.parse(stored.provider_result_json), {
      ...Object.fromEntries(Object.entries(result).filter(([key]) => key !== "cleanup")), cleanup_state: "confirmed",
    });
    assert.equal(stored.cleanup_confirmed_at, 10);
    const state = await trainingPlanState({ DB }, "owner", runId);
    assert.equal(state.machine_state.state, "succeeded");
    assert.equal(state.machine_state.cleanup_state, "confirmed");
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { ...result, state: "failed" }, 11), false, "conflicting terminal observations cannot overwrite the first");
    assert.equal((await loadApprovedTrainingPlan(DB, "owner", runId, fingerprint)).run_id, runId);
    await assert.rejects(loadApprovedTrainingPlan(DB, "other-owner", runId, fingerprint),
      { message: "RUN_NOT_FOUND" });
  } finally {
    db.close();
  }
});

test("training persistence rejects conflicting cleanup aliases without writing state", async () => {
  const runId = "a".repeat(32);
  const fingerprint = "b".repeat(64);
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "owner_selected_python" }, expiresAt: 1000 });
  try {
    assert.equal(await persistTrainingObservation(DB, "owner", runId, fingerprint,
      { state: "running", cleanup_state: "pending", cleanup: "confirmed" }, 10), false);
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { state: "failed", cleanup_state: "pending", cleanup: "confirmed" }, 10), false);
    const stored = db.prepare("SELECT provider_observation_json,provider_result_json FROM training_plans WHERE id=?")
      .get(runId);
    assert.equal(stored.provider_observation_json, null);
    assert.equal(stored.provider_result_json, null);
  } finally { db.close(); }
});

test("MAP terminal result keeps its native checkpoint contract and cleanup evidence", async () => {
  const runId = "a".repeat(32);
  const fingerprint = "b".repeat(64);
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "map_training" }, expiresAt: 1000 });
  try {
    const result = { execution_kind: "map_training", state: "succeeded", cleanup: "confirmed",
      gpu_used: true, steps: 100, dataset: "papers", run_name: "map44m",
      source_sha: "c".repeat(40), image_digest: "sha256:" + "d".repeat(64),
      checkpoint: { filename: "step-000000100-abcdef12.pt", size_bytes: 2048, sha256: "e".repeat(64) } };
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { ...result, checkpoint: { ...result.checkpoint, sha256: "e".repeat(64) + "\n" } }, 10), false);
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { ...result, checkpoint: { ...result.checkpoint, filename: "step-000000100-abcdef12.pt\n" } }, 10), false);
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint, result, 10), true);
    const stored = db.prepare("SELECT provider_result_json,cleanup_confirmed_at FROM training_plans WHERE id=?")
      .get(runId);
    assert.deepEqual(JSON.parse(stored.provider_result_json), {
      ...Object.fromEntries(Object.entries(result).filter(([key]) => key !== "cleanup")), cleanup_state: "confirmed",
    });
    assert.equal(stored.cleanup_confirmed_at, 10);
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { ...result, checkpoint: { ...result.checkpoint, filename: "checkpoint.pt" } }, 11), false);
  } finally { db.close(); }
});
