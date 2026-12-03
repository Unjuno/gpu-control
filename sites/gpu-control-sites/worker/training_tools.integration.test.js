import assert from "node:assert/strict";
import test from "node:test";
import { createTrainingPlanFixture } from "../test-support/training_plan_fixture.js";
import { handleTrainingTool } from "./training_tools.js";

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
    const result = { state: "succeeded", cleanup_state: "unknown", gpu_used: true,
      checkpoint: { filename: "step-000000100-abcdef12.pt", size_bytes: 2048, sha256: "e".repeat(64) },
      artifacts: [{ artifact_id: "f".repeat(64), path: "artifacts/model.zip", size_bytes: 20, sha256: "d".repeat(64) }] };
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
    const stored = db.prepare("SELECT provider_result_json,cleanup_confirmed_at FROM training_plans WHERE id=?")
      .get(runId);
    assert.equal(stored.provider_result_json, null);
    assert.equal(stored.cleanup_confirmed_at, null);
    await assert.rejects(() => handleTrainingTool("training_checkpoint", {
      run_id: runId, offset: 0, max_bytes: 1024,
    }, { env: { DB }, owner: "owner", delegate: async () => {
      throw new Error("checkpoint must not be delegated before cleanup confirmation");
    } }), { message: "RESULT_NOT_READY" });
    await assert.rejects(() => handleTrainingTool("training_artifact", {
      run_id: runId, artifact_id: "f".repeat(64), path: "artifacts/model.zip", offset: 0, max_bytes: 1024,
    }, { env: { DB }, owner: "owner", delegate: async () => {
      throw new Error("artifact must not be delegated before cleanup confirmation");
    } }), { message: "RESULT_NOT_READY" });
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
        checkpoint: { filename: "step-000000100-abcdef12.pt", size_bytes: 2048, sha256: "e".repeat(64) } }),
    });
    assert.equal(response.machine_state.state, "succeeded");
    assert.equal(response.machine_state.cleanup_state, "confirmed");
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
