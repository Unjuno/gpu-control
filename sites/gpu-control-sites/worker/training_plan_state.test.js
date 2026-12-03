import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { createTrainingPlanFixture } from "../test-support/training_plan_fixture.js";
import { loadApprovedTrainingPlan, persistTrainingTerminalResult } from "./training_plan_state.js";
import { persistedTrainingCleanupState, trainingCleanupState } from "./training_cleanup_state.js";
import { readPersistedTrainingProviderResult } from "./training_provider_result.js";

const cleanupCases = JSON.parse(readFileSync(new URL("../contracts/training-cleanup-state-cases.json", import.meta.url), "utf8"));

test("training cleanup alias normalization follows cross-runtime contract cases", () => {
  assert.equal(cleanupCases.schema_version, 1);
  for (const example of cleanupCases.cases) {
    if (example.expected === null) {
      assert.throws(() => trainingCleanupState(example.result),
        { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" }, example.name);
    } else {
      assert.equal(trainingCleanupState(example.result), example.expected, example.name);
    }
  }
});

test("persisted training cleanup state comes from dispatch and confirmation timestamps", () => {
  assert.equal(persistedTrainingCleanupState(null, null), "not_required");
  assert.equal(persistedTrainingCleanupState(100, null), "unknown");
  assert.equal(persistedTrainingCleanupState(100, 120), "confirmed");
});

test("status and list share bounded durable terminal-result decoding", () => {
  const result = { state: "succeeded", cleanup: "confirmed", gpu_used: true };
  assert.deepEqual(readPersistedTrainingProviderResult(JSON.stringify(result)), {
    state: "succeeded", cleanup_state: "confirmed", gpu_used: true,
  });
  for (const value of [null, {}, "not-json", " ".repeat(65537), JSON.stringify([]),
    JSON.stringify({ state: "dispatching", cleanup_state: "confirmed" }),
    JSON.stringify({ state: "failed", cleanup_state: "pending" }),
    JSON.stringify({ state: "cancelled", cleanup_state: "confirmed", cleanup: "pending" })]) {
    assert.equal(readPersistedTrainingProviderResult(value), null);
  }
});

test("terminal provider result is owner/fingerprint bound, write-once, and size bounded", async () => {
  const runId = "a".repeat(32);
  const fingerprint = "b".repeat(64);
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { repository: "owner/project", commit: "c".repeat(40) }, expiresAt: 1000 });
  try {
    const result = { state: "succeeded", cleanup_state: "confirmed", gpu_used: true, exit_code: 0,
      checkpoint: { filename: "checkpoint.pt", size_bytes: 5, sha256: "d".repeat(64) },
      metrics: { filename: "metrics.json", size_bytes: 2, sha256: "e".repeat(64), values: { loss: 0.5 } },
      artifacts: [] };
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { ...result, cleanup_state: "pending" }, 10), false);
    assert.equal(await persistTrainingTerminalResult(DB, "other-owner", runId, fingerprint, result, 10), false);
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, "e".repeat(64), result, 10), false);
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { ...result, output: "x".repeat(8193) }, 10), false);
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint, result, 10), true);
    const stored = db.prepare("SELECT provider_result_json,cleanup_confirmed_at FROM training_plans WHERE id=?")
      .get(runId);
    assert.deepEqual(JSON.parse(stored.provider_result_json), result);
    assert.equal(stored.cleanup_confirmed_at, 10);
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { ...result, state: "failed" }, 11), false, "conflicting terminal observations cannot overwrite the first");
    assert.equal((await loadApprovedTrainingPlan(DB, "owner", runId, fingerprint)).run_id, runId);
    await assert.rejects(loadApprovedTrainingPlan(DB, "other-owner", runId, fingerprint),
      { message: "RUN_NOT_FOUND" });
  } finally {
    db.close();
  }
});

test("MAP terminal result keeps its native checkpoint contract and cleanup evidence", async () => {
  const runId = "a".repeat(32);
  const fingerprint = "b".repeat(64);
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "map_training" }, expiresAt: 1000 });
  try {
    const result = { execution_kind: "map_training", state: "succeeded", cleanup_state: "confirmed",
      gpu_used: true, steps: 100, dataset: "papers", run_name: "map44m",
      source_sha: "c".repeat(40), image_digest: "sha256:" + "d".repeat(64),
      checkpoint: { filename: "step-000000100-abcdef12.pt", size_bytes: 2048, sha256: "e".repeat(64) } };
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint, result, 10), true);
    const stored = db.prepare("SELECT provider_result_json,cleanup_confirmed_at FROM training_plans WHERE id=?")
      .get(runId);
    assert.deepEqual(JSON.parse(stored.provider_result_json), result);
    assert.equal(stored.cleanup_confirmed_at, 10);
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { ...result, checkpoint: { ...result.checkpoint, filename: "checkpoint.pt" } }, 11), false);
  } finally { db.close(); }
});

test("legacy cleanup alias is normalized and conflicting or unknown claims are rejected", async () => {
  const runId = "c".repeat(32);
  const fingerprint = "d".repeat(64);
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { repository: "owner/project", commit: "e".repeat(40) }, expiresAt: 1000 });
  try {
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { state: "failed", cleanup: "confirmed" }, 10), true);
    const stored = JSON.parse(db.prepare("SELECT provider_result_json FROM training_plans WHERE id=?")
      .get(runId).provider_result_json);
    assert.deepEqual(stored, { state: "failed", cleanup_state: "confirmed" });
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { state: "failed", cleanup_state: "confirmed", cleanup: "pending" }, 11), false);
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { state: "failed", cleanup_state: "provider_gone" }, 11), false);
  } finally { db.close(); }
});
