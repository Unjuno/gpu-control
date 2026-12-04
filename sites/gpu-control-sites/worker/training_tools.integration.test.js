import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import test from "node:test";
import { createTrainingPlanFixture } from "../test-support/training_plan_fixture.js";
import { handleTrainingTool } from "./training_tools.js";
import { listTrainingSources } from "./training_source.js";
import { trainingPlanState } from "./training_plan_state.js";
import { persistTrainingObservation, persistTrainingTerminalResult } from "./training_provider_observations.js";

test("missing owner-training adapter journal stays uncertain and cannot resubmit", async () => {
  const runId = "a".repeat(32);
  const fingerprint = "b".repeat(64);
  const plan = { execution_kind: "owner_selected_python", run_id: runId };
  const row = {
    fingerprint,
    plan_json: JSON.stringify(plan),
    expires_at: Math.floor(Date.now() / 1000) + 600,
    cancelled_at: null,
    dispatch_claimed_at: Math.floor(Date.now() / 1000) - 1,
    dispatch_rejection: null,
    cleanup_confirmed_at: null,
  };
  const env = { MAP_TRAINING_ADMISSION_ENABLED: "true", DB: {
    prepare(sql) {
      return { bind() { return { first: async () => {
        if (sql.includes("FROM training_plans")) return row;
        if (sql.includes("FROM training_authorizations")) return null;
        throw new Error(`unexpected query: ${sql}`);
      }, run: async () => ({ meta: { changes: 0 } }) }; } };
    },
  } };
  const delegatedCalls = [];
  const delegate = async (_env, _owner, tool, args) => {
    delegatedCalls.push({ tool, args });
    return { state: "not_found" };
  };
  const services = { env, owner: "owner", delegate, isConfigured: () => true,
    getSourceToken: async () => null };

  const status = await handleTrainingTool("training_status", { run_id: runId }, services);
  assert.equal(status.machine_state.state, "uncertain");
  assert.equal(status.machine_state.provider_resource_created, "unknown");
  assert.equal(status.machine_state.cleanup_state, "unknown");
  assert.equal(status.blocking_reason, "SUBMISSION_OUTCOME_UNCONFIRMED");
  assert.match(status.human_summary, /二重実行を避けて同じrunの照合/);
  assert.deepEqual(status.next_allowed_actions, ["training_status"]);

  const cancel = await handleTrainingTool("training_cancel", { run_id: runId }, services);
  assert.equal(cancel.machine_state.state, "uncertain");
  assert.equal(cancel.machine_state.provider_resource_created, "unknown");
  assert.equal(cancel.machine_state.cleanup_state, "unknown");
  assert.equal(cancel.blocking_reason, "SUBMISSION_OUTCOME_UNCONFIRMED");

  const repeatedSubmit = await handleTrainingTool("training_submit", {
    run_id: runId, plan_fingerprint: fingerprint, approved_plan: plan,
  }, services);
  assert.equal(repeatedSubmit.machine_state.state, "dispatching");
  assert.deepEqual(delegatedCalls, [
    { tool: "training_status", args: { run_id: runId, plan_fingerprint: fingerprint, approved_plan: plan } },
    { tool: "training_cancel", args: { run_id: runId, plan_fingerprint: fingerprint, approved_plan: plan } },
  ]);
});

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

test("provider observations cannot regress execution or cleanup evidence", async () => {
  const runId = "1".repeat(32);
  const fingerprint = "2".repeat(64);
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "owner_selected_python" }, expiresAt: Math.floor(Date.now() / 1000) + 600 });
  try {
    assert.equal(await persistTrainingObservation(DB, "owner", runId, fingerprint,
      { state: "running", cleanup_state: "pending" }, 10), true);
    assert.equal(await persistTrainingObservation(DB, "owner", runId, fingerprint,
      { state: "staging", cleanup_state: "unknown" }, 11), false);
    assert.equal(await persistTrainingObservation(DB, "owner", runId, fingerprint,
      { state: "cancel_requested", cleanup_state: "pending" }, 12), true);
    assert.equal(await persistTrainingObservation(DB, "owner", runId, fingerprint,
      { state: "running", cleanup_state: "pending" }, 13), false);
    assert.equal(await persistTrainingObservation(DB, "owner", runId, fingerprint,
      { state: "cancel_requested", cleanup_state: "unknown" }, 14), false);
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { state: "failed", execution_kind: "owner_selected_python", cleanup_state: "unknown", failure_code: "TRAINING_FAILED" }, 15), true);
    const cleanupPending = await trainingPlanState({ DB }, "owner", runId);
    assert.equal(cleanupPending.machine_state.state, "cleanup_pending");
    assert.equal(cleanupPending.machine_state.execution_state, "failed");
    assert.equal(cleanupPending.machine_state.cleanup_state, "pending");
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { state: "succeeded", execution_kind: "owner_selected_python", cleanup: "confirmed", gpu_used: true,
        exit_code: 0, checkpoint: { filename: "checkpoint.pt", size_bytes: 5, sha256: "d".repeat(64) },
        metrics: { filename: "metrics.json", size_bytes: 2, sha256: "e".repeat(64), values: { loss: 0.2 } },
        artifacts: [] }, 16), false);
    assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
      { state: "failed", execution_kind: "owner_selected_python", cleanup: "confirmed", failure_code: "TRAINING_FAILED" }, 17), true);
    const cleaned = await trainingPlanState({ DB }, "owner", runId);
    assert.equal(cleaned.machine_state.state, "failed");
    assert.equal(cleaned.machine_state.cleanup_state, "confirmed");
    const saved = db.prepare("SELECT provider_observation_json FROM training_plans WHERE id=?").get(runId);
    assert.deepEqual(JSON.parse(saved.provider_observation_json), {
      state: "failed", execution_kind: "owner_selected_python", failure_code: "TRAINING_FAILED", cleanup_state: "confirmed",
    });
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

test("a stale concurrent status response returns the latest durable terminal result", async () => {
  const runId = "b".repeat(32);
  const fingerprint = "c".repeat(64);
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "owner_selected_python" }, expiresAt: Math.floor(Date.now() / 1000) + 600 });
  const terminal = { state: "succeeded", execution_kind: "owner_selected_python", cleanup: "confirmed",
    gpu_used: true, exit_code: 0,
    checkpoint: { filename: "checkpoint.pt", size_bytes: 5, sha256: "d".repeat(64) },
    metrics: { filename: "metrics.json", size_bytes: 2, sha256: "e".repeat(64), values: { loss: 0.2 } },
    artifacts: [] };
  try {
    const response = await handleTrainingTool("training_status", { run_id: runId }, {
      env: { DB }, owner: "owner", isConfigured: () => true,
      delegate: async () => {
        assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint, terminal, 12), true);
        return { state: "running", cleanup_state: "pending" };
      },
    });

    assert.equal(response.machine_state.state, "succeeded");
    assert.equal(response.machine_state.cleanup_state, "confirmed");
    assert.deepEqual(response.machine_state.checkpoint, terminal.checkpoint);
    assert.match(response.human_summary, /最新の永続状態/);
  } finally { db.close(); }
});

test("a conflicting stale terminal poll returns the already persisted result", async () => {
  const runId = "a".repeat(32);
  const fingerprint = "b".repeat(64);
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "owner_selected_python" }, expiresAt: Math.floor(Date.now() / 1000) + 600 });
  try {
    const response = await handleTrainingTool("training_status", { run_id: runId }, {
      env: { DB }, owner: "owner", isConfigured: () => true,
      delegate: async () => {
        assert.equal(await persistTrainingTerminalResult(DB, "owner", runId, fingerprint,
          { state: "failed", execution_kind: "owner_selected_python", cleanup: "confirmed",
            failure_code: "PROVIDER_FAILURE_A" }, 18), true);
        return { state: "failed", cleanup: "confirmed", failure_code: "PROVIDER_FAILURE_B" };
      },
    });

    assert.equal(response.machine_state.state, "failed");
    assert.equal(response.machine_state.failure_code, "PROVIDER_FAILURE_A");
    assert.equal(response.machine_state.cleanup_state, "confirmed");
    assert.equal(response.machine_state.provider_observation_persisted, false);
    assert.match(response.human_summary, /最新の永続状態/);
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

test("terminal provider execution with unconfirmed cleanup stays pending and cannot expose results", async () => {
  const runId = "9".repeat(32);
  const fingerprint = "8".repeat(64);
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "map_training" }, expiresAt: Math.floor(Date.now() / 1000) + 300 });
  try {
    const artifactId = createHash("sha256").update("artifacts/model.zip").digest("hex");
    const result = { state: "succeeded", cleanup_state: "unknown", gpu_used: true, steps: 100,
      checkpoint: { filename: "step-000000100-abcdef12.pt", size_bytes: 2048, sha256: "e".repeat(64) },
      artifacts: [{ artifact_id: artifactId,
        path: "artifacts/model.zip", size_bytes: 20, sha256: "d".repeat(64) }] };
    const response = await handleTrainingTool("training_status", { run_id: runId }, {
      env: { DB }, owner: "owner", isConfigured: () => true,
      delegate: async (_env, _owner, name) => {
        if (name === "training_status") return result;
        throw new Error(`unexpected delegation: ${name}`);
      },
    });
    assert.equal(response.machine_state.state, "cleanup_pending");
    assert.equal(response.machine_state.execution_state, "succeeded");
    assert.equal(response.machine_state.cleanup_state, "unknown");
    assert.equal(response.blocking_reason, "CLEANUP_UNCONFIRMED");
    assert.match(response.human_summary, /cleanupは未確認/);
    assert.deepEqual(response.next_allowed_actions, ["training_status"]);
    assert.equal(Object.hasOwn(response.machine_state, "checkpoint"), false);
    assert.equal(Object.hasOwn(response.machine_state, "checkpoint_download"), false);
    assert.equal(Object.hasOwn(response.machine_state, "artifacts"), false);
    assert.equal(Object.hasOwn(response.machine_state, "output"), false);
    const stored = db.prepare("SELECT provider_result_json,provider_observation_json,cleanup_confirmed_at FROM training_plans WHERE id=?")
      .get(runId);
    assert.equal(stored.provider_result_json, null);
    assert.deepEqual(JSON.parse(stored.provider_observation_json), { ...result,
      execution_kind: "map_training", cleanup_state: "unknown" });
    assert.equal(stored.cleanup_confirmed_at, null);
    const listed = await listTrainingSources(DB, "owner", {});
    assert.equal(listed.machine_state.runs[0].state, "cleanup_pending");
    assert.equal(listed.machine_state.runs[0].execution_state, "succeeded");
    assert.equal(listed.machine_state.runs[0].cleanup_state, "unknown");
    const afterWorkerRestart = await handleTrainingTool("training_status", { run_id: runId }, {
      env: { DB }, owner: "owner", isConfigured: () => true,
      delegate: async () => { throw new Error("adapter unavailable"); },
    });
    assert.equal(afterWorkerRestart.machine_state.state, "cleanup_pending");
    assert.equal(afterWorkerRestart.machine_state.execution_state, "succeeded");
    assert.equal(afterWorkerRestart.machine_state.cleanup_state, "unknown");
    await assert.rejects(() => handleTrainingTool("training_checkpoint", {
      run_id: runId, offset: 0, max_bytes: 1024,
    }, { env: { DB }, owner: "owner", delegate: async () => {
      throw new Error("checkpoint must not be delegated before cleanup confirmation");
    } }), { message: "RESULT_NOT_READY" });
    await assert.rejects(() => handleTrainingTool("training_artifact", {
      run_id: runId, artifact_id: artifactId, path: "artifacts/model.zip", offset: 0, max_bytes: 1024,
    }, { env: { DB }, owner: "owner", delegate: async () => {
      throw new Error("artifact must not be delegated before cleanup confirmation");
    } }), { message: "RESULT_NOT_READY" });
  } finally { db.close(); }
});

test("failed terminal provider observations remain cleanup-pending in list and exact status", async () => {
  const runId = "7".repeat(32);
  const fingerprint = "6".repeat(64);
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "map_training" }, expiresAt: Math.floor(Date.now() / 1000) + 300 });
  try {
    const result = { state: "failed", cleanup_state: "unknown", failure_code: "TRAINING_RUNTIME_LIMIT",
      gpu_used: true, steps: 124,
      checkpoint: { filename: "step-000000124-7f58565f.pt", size_bytes: 2048, sha256: "e".repeat(64) } };
    const status = await handleTrainingTool("training_status", { run_id: runId }, {
      env: { DB }, owner: "owner", isConfigured: () => true,
      delegate: async () => result,
    });
    assert.equal(status.machine_state.state, "cleanup_pending");
    assert.equal(status.machine_state.execution_state, "failed");
    assert.equal(status.machine_state.cleanup_state, "unknown");
    assert.equal(status.blocking_reason, "CLEANUP_UNCONFIRMED");
    assert.deepEqual(status.next_allowed_actions, ["training_status"]);
    assert.equal(Object.hasOwn(status.machine_state, "failure_code"), false);
    assert.equal(Object.hasOwn(status.machine_state, "checkpoint"), false);

    const stored = db.prepare("SELECT provider_result_json,provider_observation_json,cleanup_confirmed_at FROM training_plans WHERE id=?")
      .get(runId);
    assert.equal(stored.provider_result_json, null);
    assert.equal(stored.cleanup_confirmed_at, null);
    assert.deepEqual(JSON.parse(stored.provider_observation_json), { ...result,
      execution_kind: "map_training", cleanup_state: "unknown" });

    const list = await listTrainingSources(DB, "owner", {});
    const listed = list.machine_state.runs.find((run) => run.run_id === runId);
    assert.equal(listed.state, "cleanup_pending");
    assert.equal(listed.execution_state, "failed");
    assert.equal(listed.cleanup_state, "unknown");
    assert.equal(Object.hasOwn(listed, "checkpoint"), false);
  } finally { db.close(); }
});

test("MAP terminal status persists the adapter cleanup_state and native checkpoint result", async () => {
  const runId = "a".repeat(32);
  const fingerprint = "b".repeat(64);
  const { sqlite: db, DB } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "map_training" }, expiresAt: Math.floor(Date.now() / 1000) + 300 });
  try {
    const response = await handleTrainingTool("training_status", { run_id: runId }, {
      env: { DB }, owner: "owner", isConfigured: () => true,
      delegate: async () => ({ state: "succeeded", cleanup_state: "confirmed", gpu_used: true,
        steps: 100, dataset: "papers", run_name: "map44m", source_sha: "c".repeat(40),
        image_digest: "sha256:" + "d".repeat(64),
        checkpoint: { filename: "step-000000100-abcdef12.pt", size_bytes: 2048, sha256: "e".repeat(64) },
        provider_debug_token: "must-not-escape-the-persistence-boundary" }),
    });
    assert.equal(response.machine_state.state, "succeeded");
    assert.equal(response.machine_state.cleanup_state, "confirmed");
    assert.equal(Object.hasOwn(response.machine_state, "provider_debug_token"), false);
    const stored = db.prepare("SELECT provider_result_json,cleanup_confirmed_at FROM training_plans WHERE id=?")
      .get(runId);
    assert.equal(stored.cleanup_confirmed_at > 0, true);
    assert.deepEqual(JSON.parse(stored.provider_result_json), {
      state: "succeeded", cleanup_state: "confirmed", execution_kind: "map_training", gpu_used: true,
      steps: 100, dataset: "papers", run_name: "map44m", source_sha: "c".repeat(40),
      image_digest: "sha256:" + "d".repeat(64),
      checkpoint: { filename: "step-000000100-abcdef12.pt", size_bytes: 2048, sha256: "e".repeat(64) },
    });
  } finally { db.close(); }
});

test("legacy adapter cleanup alias is normalized; invalid cleanup assertions fail closed", async () => {
  const runId = "2".repeat(32);
  const fingerprint = "3".repeat(64);
  const makeFixture = () => createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "map_training" }, expiresAt: Math.floor(Date.now() / 1000) + 300 });
  const legacy = makeFixture();
  try {
    const response = await handleTrainingTool("training_status", { run_id: runId }, {
      env: { DB: legacy.DB }, owner: "owner", isConfigured: () => true,
      delegate: async () => ({ state: "succeeded", cleanup: "confirmed", gpu_used: true,
        steps: 100, checkpoint: { filename: "step-000000100-abcdef12.pt", size_bytes: 2048,
          sha256: "e".repeat(64) } }),
    });
    assert.equal(response.machine_state.state, "succeeded");
    assert.equal(response.machine_state.cleanup_state, "confirmed");
    assert.equal(Object.hasOwn(response.machine_state, "cleanup"), false);
  } finally { legacy.sqlite.close(); }

  for (const cleanup of ["provider_gone", "pending"]) {
    const fixture = makeFixture();
    try {
      await assert.rejects(() => handleTrainingTool("training_status", { run_id: runId }, {
        env: { DB: fixture.DB }, owner: "owner", isConfigured: () => true,
        delegate: async () => ({ state: "succeeded", cleanup_state: "confirmed", cleanup,
          gpu_used: true, steps: 100,
          checkpoint: { filename: "step-000000100-abcdef12.pt", size_bytes: 2048,
            sha256: "e".repeat(64) } }),
      }), { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" });
    } finally { fixture.sqlite.close(); }
  }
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
