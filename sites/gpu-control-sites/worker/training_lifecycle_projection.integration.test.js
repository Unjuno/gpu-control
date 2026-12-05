import assert from "node:assert/strict";
import test from "node:test";
import { createTrainingPlanFixture } from "../test-support/training_plan_fixture.js";
import { handleTrainingTool } from "./training_tools.js";
import { listTrainingSources } from "./training_source.js";
import { trainingPlanState } from "./training_plan_state.js";
import { persistTrainingObservation, persistTrainingTerminalResult } from "./training_provider_observations.js";


test("training list and exact status share the persisted run-state projection", async () => {
  const runId = "c".repeat(32);
  const fingerprint = "d".repeat(64);
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "map_training" }, expiresAt: Math.floor(Date.now() / 1000) + 600 });
  try {
    const assertSameProjection = async (expectedState, expectedCleanup, expectedExecution) => {
      const list = await listTrainingSources(DB, "owner", {});
      const status = await trainingPlanState({ DB }, "owner", runId);
      const listedRun = list.machine_state.runs.find((run) => run.run_id === runId);
      assert.equal(listedRun.state, expectedState);
      assert.equal(status.machine_state.state, expectedState);
      assert.equal(listedRun.cleanup_state, expectedCleanup);
      assert.equal(status.machine_state.cleanup_state, expectedCleanup);
      assert.equal(listedRun.execution_state, expectedExecution);
      assert.equal(status.machine_state.execution_state, expectedExecution);
    };

    await assertSameProjection("dispatching", "unknown", undefined);
    assert.equal(await persistTrainingObservation(DB, "owner", runId, fingerprint,
      { state: "running", cleanup_state: "unknown" }, 10), true);
    await assertSameProjection("running", "unknown", undefined);
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { state: "failed", cleanup_state: "pending", failure_code: "TRAINING_FAILED" }, 11), true);
    await assertSameProjection("cleanup_pending", "pending", "failed");
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { state: "failed", cleanup: "confirmed", failure_code: "TRAINING_FAILED" }, 12), true);
    await assertSameProjection("failed", "confirmed", undefined);
  } finally { db.close(); }
});

test("legacy terminal result without cleanup confirmation is listed as cleanup pending", async () => {
  const runId = "f".repeat(32);
  const fingerprint = "e".repeat(64);
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "map_training" }, expiresAt: Math.floor(Date.now() / 1000) + 600 });
  try {
    for (const cleanup_state of ["unknown", "confirmed"]) {
      const legacyResult = { state: "succeeded", cleanup_state, gpu_used: true,
        steps: 100, checkpoint: { filename: "step-000000100-abcdef12.pt", size_bytes: 2048,
          sha256: "a".repeat(64) } };
      db.prepare(`UPDATE training_plans SET provider_result_json=?, provider_observation_json=NULL,
        cleanup_confirmed_at=NULL WHERE id=?`).run(JSON.stringify(legacyResult), runId);

      const list = await listTrainingSources(DB, "owner", {});
      const status = await trainingPlanState({ DB }, "owner", runId);
      const refreshedStatus = await handleTrainingTool("training_status", { run_id: runId }, {
        env: { DB }, owner: "owner", isConfigured: () => true,
        delegate: async () => { throw new Error("adapter unavailable"); },
      });
      const listedRun = list.machine_state.runs.find((run) => run.run_id === runId);
      for (const [label, projection] of Object.entries({
        listedRun, status: status.machine_state, refreshedStatus: refreshedStatus.machine_state,
      })) {
        assert.equal(projection.state, "cleanup_pending");
        assert.equal(projection.execution_state, "succeeded", label);
        assert.equal(projection.cleanup_state, "unknown");
        assert.equal(Object.hasOwn(projection, "checkpoint"), false);
        assert.equal(Object.hasOwn(projection, "provider_result"), false);
      }
    }
  } finally { db.close(); }
});

test("nonterminal training status returns only bounded persisted provider fields", async () => {
  const runId = "3".repeat(32);
  const fingerprint = "4".repeat(64);
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "owner_selected_python" }, expiresAt: Math.floor(Date.now() / 1000) + 600 });
  try {
    const response = await handleTrainingTool("training_status", { run_id: runId }, {
      env: { DB }, owner: "owner", isConfigured: () => true,
      delegate: async () => ({ state: "running", cleanup_state: "pending",
        checkpoint: { url: "https://provider.invalid/checkpoint" },
        artifacts: [{ url: "https://provider.invalid/private-artifact" }],
        metrics: { loss: 0.2 }, output: "private provider log" }),
    });

    assert.equal(response.machine_state.state, "running");
    assert.equal(response.machine_state.cleanup_state, "pending");
    for (const key of ["checkpoint", "artifacts", "metrics", "output"]) {
      assert.equal(Object.hasOwn(response.machine_state, key), false, `${key} must stay hidden before terminal cleanup`);
    }
    const saved = db.prepare("SELECT provider_observation_json FROM training_plans WHERE id=?").get(runId);
    assert.deepEqual(JSON.parse(saved.provider_observation_json), { state: "running", cleanup_state: "pending" });
  } finally { db.close(); }
});

test("a persisted admission rejection is blocked in both training list and status", async () => {
  const runId = "e".repeat(32);
  const fingerprint = "f".repeat(64);
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "map_training" }, expiresAt: Math.floor(Date.now() / 1000) + 600 });
  try {
    db.prepare("UPDATE training_plans SET dispatch_rejection=? WHERE id=?")
      .run("TRAINING_ADMISSION_DISABLED", runId);
    const list = await listTrainingSources(DB, "owner", {});
    const status = await trainingPlanState({ DB }, "owner", runId);
    const listedRun = list.machine_state.runs.find((run) => run.run_id === runId);
    assert.equal(listedRun.state, "blocked");
    assert.equal(listedRun.reason, "TRAINING_ADMISSION_DISABLED");
    assert.equal(status.machine_state.state, "blocked");
    assert.equal(status.machine_state.reason, "TRAINING_ADMISSION_DISABLED");
    assert.equal(status.blocking_reason, "TRAINING_ADMISSION_DISABLED");
    assert.match(status.human_summary, /受付が停止/);
  } finally { db.close(); }
});

test("a durable terminal training result survives adapter journal loss", async () => {
  const runId = "c".repeat(32);
  const fingerprint = "d".repeat(64);
  const providerResult = { state: "succeeded", cleanup: "confirmed", gpu_used: true,
    exit_code: 0, checkpoint: { filename: "checkpoint.pt", size_bytes: 10, sha256: "e".repeat(64) },
    artifacts: [] };
  const row = { fingerprint, plan_json: JSON.stringify({ execution_kind: "owner_selected_python", run_id: runId }),
    expires_at: 1, cancelled_at: null, dispatch_claimed_at: 2, dispatch_rejection: null,
    cleanup_confirmed_at: 5, provider_result_json: JSON.stringify(providerResult) };
  const env = { DB: { prepare(sql) { return { bind(...values) { return {
    first: async () => sql.includes("FROM training_plans") ? row : null,
    run: async () => ({ meta: { changes: 0 } }),
  }; } }; } } };
  let delegateCalls = 0;
  const response = await handleTrainingTool("training_status", { run_id: runId }, {
    env, owner: "owner", delegate: async () => { delegateCalls++; throw new Error("must use D1 result"); },
    isConfigured: () => false,
  });
  assert.equal(response.machine_state.state, "succeeded");
  assert.equal(response.machine_state.gpu_used, true);
  assert.equal(response.machine_state.cleanup_state, "confirmed");
  assert.equal(Object.hasOwn(response.machine_state, "cleanup"), false);
  assert.equal(delegateCalls, 0);

});

test("MAP runtime-limit failures keep one checkpoint-recovery action available", async () => {
  const runId = "f".repeat(32);
  const fingerprint = "e".repeat(64);
  const plan = { execution_kind: "map_training", run_id: runId };
  const result = { state: "failed", cleanup_state: "confirmed", failure_code: "TRAINING_RUNTIME_LIMIT" };
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint, plan,
    expiresAt: Math.floor(Date.now() / 1000) + 300, cleanupConfirmedAt: 2, providerResult: result });
  try {
    const calls = [];
    const services = { env: { DB }, owner: "owner", isConfigured: () => true,
      delegate: async (_env, _owner, tool, args) => {
        calls.push({ tool, args });
        return { state: "succeeded", checkpoint_chunk: { offset: 0, eof: true, data_base64: "YQ==" } };
      } };
    const status = await handleTrainingTool("training_status", { run_id: runId }, services);
    assert.equal(status.machine_state.state, "failed");
    assert.deepEqual(status.next_allowed_actions, ["training_checkpoint"]);
    const checkpoint = await handleTrainingTool("training_checkpoint", { run_id: runId,
      offset: 0, max_bytes: 1024 }, services);
    assert.equal(checkpoint.machine_state.eof, true);
    assert.equal(calls.length, 1);
    assert.equal(calls[0].tool, "training_checkpoint");
    assert.deepEqual(calls[0].args.approved_plan, { ...plan, run_id: runId });
  } finally { db.close(); }
});
