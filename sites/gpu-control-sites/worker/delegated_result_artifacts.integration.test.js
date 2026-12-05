import assert from "node:assert/strict";
import test from "node:test";
import { environment } from "../test-support/worker_integration_fixtures.js";
import { maybeDelegateRunTool } from "./delegated_experiment_operations.js";
import { providerAdapterTestPlan } from "./provider_adapter_plan.fixture.test.js";

test("delegated artifacts are withheld while provider cleanup is pending", async () => {
  const runId = "6".repeat(32);
  const fingerprint = "b".repeat(64);
  const approvedPlan = providerAdapterTestPlan();
  const savedResponse = { schema_version: 2, status: "pending", machine_state: {
    run_id: runId, state: "running", cleanup_state: "pending",
    result: { external_artifacts: [{ service: "huggingface_hub", run_id: runId,
      path_in_repo: `runs/${runId}/output.zip`, revision: "c".repeat(40) }] },
  } };
  const plan = { id: runId, owner_id: "test-owner", fingerprint, workload: approvedPlan.workload,
    approved_plan_json: JSON.stringify(approvedPlan), state: "submitted", created_at: 1,
    expires_at: 9999999999, provider_handle_json: JSON.stringify({ provider: "kaggle", run_id: runId,
      plan_fingerprint: fingerprint, transport: "modal_spawn_v1" }), provider_state: "running",
    provider_response_json: JSON.stringify(savedResponse), updated_at: 2, cancelled_at: null,
    terminal_at: null, source_run_id: null, submit_attempted_at: 2 };
  const env = environment();
  env.DB.prepare = (sql) => ({ bind() { return { async first() {
    if (sql.includes("FROM gateway_delegated_plans")) return plan;
    if (sql.includes("p.provider='runpod_gpu'")) return null;
    throw new Error(`unexpected query: ${sql}`);
  } }; } });
  const originalFetch = globalThis.fetch;
  let providerCalls = 0;
  globalThis.fetch = async () => { providerCalls++; throw new Error("artifact must stay unread until cleanup"); };
  try {
    const response = await maybeDelegateRunTool(env, "test-owner", "experiment_artifact", {
      run_id: runId, artifact_id: "model-bundle", offset: 0, max_bytes: 64,
    });
    assert.equal(response.status, "blocked");
    assert.equal(response.blocking_reason, "CLEANUP_UNCONFIRMED");
    assert.equal(response.machine_state.cleanup_state, "pending");
    assert.equal(providerCalls, 0);
  } finally { globalThis.fetch = originalFetch; }
});

test("delegated artifact reads reject conflicting cleanup evidence", async () => {
  const runId = "7".repeat(32);
  const approvedPlan = providerAdapterTestPlan();
  const plan = { id: runId, owner_id: "test-owner", fingerprint: "d".repeat(64),
    workload: approvedPlan.workload, approved_plan_json: JSON.stringify(approvedPlan), state: "submitted",
    created_at: 1, expires_at: 9999999999,
    provider_handle_json: JSON.stringify({ provider: "kaggle", run_id: runId,
      plan_fingerprint: "d".repeat(64), transport: "modal_spawn_v1" }),
    provider_state: "succeeded", provider_response_json: JSON.stringify({
      result: { cleanup_state: "pending" },
      machine_state: { run_id: runId, state: "succeeded", result: { cleanup_state: "confirmed",
        external_artifacts: [{ service: "huggingface_hub", run_id: runId,
          path_in_repo: `runs/${runId}/output.zip`, revision: "c".repeat(40) }] } },
    }), updated_at: 2, cancelled_at: null, terminal_at: 3, source_run_id: null, submit_attempted_at: 2 };
  const env = environment();
  env.DB.prepare = (sql) => ({ bind() { return { async first() {
    if (sql.includes("FROM gateway_delegated_plans")) return plan;
    if (sql.includes("p.provider='runpod_gpu'")) return null;
    throw new Error(`unexpected query: ${sql}`);
  } }; } });
  const originalFetch = globalThis.fetch;
  let providerCalls = 0;
  globalThis.fetch = async () => { providerCalls++; throw new Error("conflicting cleanup must block artifact reads"); };
  try {
    const response = await maybeDelegateRunTool(env, "test-owner", "experiment_artifact", {
      run_id: runId, artifact_id: "model-bundle", offset: 0, max_bytes: 64,
    });
    assert.equal(response.status, "blocked");
    assert.equal(response.blocking_reason, "CLEANUP_UNCONFIRMED");
    assert.equal(response.machine_state.cleanup_state, "unknown");
    assert.equal(providerCalls, 0);
  } finally { globalThis.fetch = originalFetch; }
});

test("experiment_result withholds payload when persisted cleanup evidence conflicts", async () => {
  const runId = "8".repeat(32);
  const fingerprint = "e".repeat(64);
  const approvedPlan = providerAdapterTestPlan();
  const plan = { id: runId, owner_id: "test-owner", fingerprint, workload: approvedPlan.workload,
    approved_plan_json: JSON.stringify(approvedPlan), state: "submitted", created_at: 1,
    expires_at: 9999999999, provider_handle_json: JSON.stringify({ provider: "kaggle", run_id: runId,
      plan_fingerprint: fingerprint, transport: "modal_spawn_v1" }), provider_state: "running",
    provider_response_json: JSON.stringify({ schema_version: 2, status: "ok",
      human_summary: "saved provider observation",
      result: { cleanup_state: "pending" },
      machine_state: { run_id: runId, state: "succeeded",
        result: { cleanup_state: "confirmed", metrics: { private_score: 0.97 } } },
      next_allowed_actions: [], blocking_reason: null }), updated_at: 2, cancelled_at: null, terminal_at: null,
    source_run_id: null, submit_attempted_at: 2 };
  const env = environment();
  env.PROVIDER_ADAPTER_URL = "https://unjuno--gpu-control-provider-adapter-provider-adapter-api.us-east.modal.run";
  env.PROVIDER_ADAPTER_KEY_ID = "sites-v1";
  env.PROVIDER_ADAPTER_HMAC_KEY_B64 = Buffer.alloc(32, 7).toString("base64");
  env.PROVIDER_ADAPTER_PROXY_TOKEN_ID = "wk-adaptertest123";
  env.PROVIDER_ADAPTER_PROXY_TOKEN_SECRET = "ws-adaptertestsecret123";
  env.DB.prepare = (sql) => ({ bind(...values) { return {
    async first() {
      if (sql.includes("FROM gateway_delegated_plans")) return plan;
      if (sql.includes("p.provider='runpod_gpu'")) return null;
      throw new Error(`unexpected read: ${sql}`);
    },
    async run() {
      if (sql.includes("UPDATE gateway_delegated_plans")) {
        plan.provider_state = values[1];
        plan.provider_response_json = values[2];
        return { meta: { changes: 1 } };
      }
      throw new Error(`unexpected write: ${sql}`);
    },
  }; } });
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => Response.json({ schema_version: 2, status: "pending",
    human_summary: "provider still reports an earlier state",
    machine_state: { run_id: runId, state: "running", cleanup_state: "unknown" },
    next_allowed_actions: ["experiment_status"], blocking_reason: null });
  try {
    const response = await maybeDelegateRunTool(env, "test-owner", "experiment_result", { run_id: runId });
    assert.equal(response.status, "blocked");
    assert.equal(response.blocking_reason, "CLEANUP_UNCONFIRMED");
    assert.equal(response.machine_state.cleanup_state, "unknown");
    assert.equal(JSON.stringify(response).includes("0.97"), false);
  } finally { globalThis.fetch = originalFetch; }
});

test("Sites withholds adapter result payloads unless the same response is terminal and clean", async () => {
  const runId = "5".repeat(32);
  const fingerprint = "b".repeat(64);
  const approvedPlan = providerAdapterTestPlan();
  const plan = { id: runId, owner_id: "test-owner", fingerprint, workload: approvedPlan.workload,
    approved_plan_json: JSON.stringify(approvedPlan), state: "submitted", created_at: 1,
    expires_at: 9999999999, provider_handle_json: JSON.stringify({ provider: "kaggle", run_id: runId,
      plan_fingerprint: fingerprint, transport: "modal_spawn_v1" }), provider_state: null,
    provider_response_json: null, updated_at: 2, cancelled_at: null, terminal_at: null,
    source_run_id: null, submit_attempted_at: 2 };
  const env = environment();
  env.PROVIDER_ADAPTER_URL = "https://unjuno--gpu-control-provider-adapter-provider-adapter-api.us-east.modal.run";
  env.PROVIDER_ADAPTER_KEY_ID = "sites-v1";
  env.PROVIDER_ADAPTER_HMAC_KEY_B64 = Buffer.alloc(32, 7).toString("base64");
  env.PROVIDER_ADAPTER_PROXY_TOKEN_ID = "wk-adaptertest123";
  env.PROVIDER_ADAPTER_PROXY_TOKEN_SECRET = "ws-adaptertestsecret123";
  env.DB.prepare = (sql) => ({ bind() { return {
    async first() {
      if (sql.includes("FROM gateway_delegated_plans")) return plan;
      if (sql.includes("p.provider='runpod_gpu'")) return null;
      throw new Error(`unexpected read: ${sql}`);
    },
    async run() {
      if (sql.includes("UPDATE gateway_delegated_plans")) return { meta: { changes: 1 } };
      throw new Error(`unexpected write: ${sql}`);
    },
  }; } });
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => Response.json({ schema_version: 2, status: "pending",
    human_summary: "provider observation", machine_state: { run_id: runId, state: "running",
      cleanup_state: "pending", result: { metrics: { score: 0.97 } } },
    next_allowed_actions: ["experiment_status"], blocking_reason: null });
  try {
    const response = await maybeDelegateRunTool(env, "test-owner", "experiment_result", { run_id: runId });
    assert.equal(response.status, "blocked");
    assert.equal(response.blocking_reason, "CLEANUP_UNCONFIRMED");
    assert.equal(response.machine_state.state, "running");
    assert.equal(response.machine_state.cleanup_state, "pending");
    assert.equal(response.machine_state.result_available, false);
    assert.equal(JSON.stringify(response).includes("0.97"), false);
  } finally { globalThis.fetch = originalFetch; }
});

test("delegated private artifact uses the exact persisted immutable reference", async () => {
  const runId = "8".repeat(32);
  const reference = {
    service: "huggingface_hub", repo_id: "Unjuno/gpu-control-orbitune-artifacts",
    repo_type: "model", path_in_repo: `runs/${runId}/orbitune-output.zip`,
    revision: "a".repeat(40), sha256: "b".repeat(64), size_bytes: 1737429,
    run_id: runId, source_sha: "c".repeat(40), private: true,
  };
  const plan = {
    id: runId, fingerprint: "d".repeat(64), workload: "orbitune-kaggle-100-step-v1",
    approved_plan_json: JSON.stringify({ runtime_seconds: 300 }), state: "submitted",
    provider_handle_json: JSON.stringify({ provider: "kaggle", run_id: runId }),
    provider_response_json: JSON.stringify({ machine_state: { state: "succeeded", cleanup_state: "confirmed" },
      result: { external_artifacts: [reference] } }),
  };
  const env = environment();
  let providerObservationWrites = 0;
  env.PROVIDER_ADAPTER_URL = "https://unjuno--gpu-control-provider-adapter-provider-adapter-api.us-east.modal.run";
  env.PROVIDER_ADAPTER_KEY_ID = "sites-v1";
  env.PROVIDER_ADAPTER_HMAC_KEY_B64 = Buffer.alloc(32, 7).toString("base64");
  env.PROVIDER_ADAPTER_PROXY_TOKEN_ID = "wk-adaptertest123";
  env.PROVIDER_ADAPTER_PROXY_TOKEN_SECRET = "ws-adaptertestsecret123";
  env.DB.prepare = (sql) => ({
    bind() {
      return {
        async first() {
          if (sql.includes("gateway_delegated_plans")) return plan;
          if (sql.includes("p.provider='runpod_gpu'")) return null;
          throw new Error(`unexpected read: ${sql}`);
        },
        async run() {
          if (sql.includes("UPDATE gateway_delegated_plans")) {
            providerObservationWrites++;
            return { meta: { changes: 1 } };
          }
          throw new Error(`unexpected write: ${sql}`);
        },
      };
    },
  });
  const originalFetch = globalThis.fetch;
  let delegatedBody;
  globalThis.fetch = async (_url, options) => {
    delegatedBody = JSON.parse(options.body);
    const offset = delegatedBody.arguments.offset;
    return Response.json({ schema_version: 2, status: "ok", human_summary: "verified",
      machine_state: { run_id: runId, state: "succeeded", artifact_id: "orbitune-output.zip",
        sha256: reference.sha256, size_bytes: reference.size_bytes, offset,
        next_offset: offset + 3, eof: false, encoding: "base64", data: "YWJj" },
      next_allowed_actions: [], blocking_reason: null });
  };
  try {
    const first = await maybeDelegateRunTool(env, "test-owner", "experiment_artifact", {
      run_id: runId, artifact_id: "orbitune-output.zip", offset: 0, max_bytes: 3,
    });
    assert.equal(first.status, "ok");
    assert.deepEqual(delegatedBody.arguments.external_artifact, reference);
    assert.equal(delegatedBody.arguments.length, 3);
    assert.equal(delegatedBody.arguments.provider_handle.run_id, runId);
    const second = await maybeDelegateRunTool(env, "test-owner", "experiment_artifact", {
      run_id: runId, artifact_id: "orbitune-output.zip", offset: 3, max_bytes: 3,
    });
    assert.equal(second.status, "ok");
    assert.equal(second.machine_state.offset, 3);
    assert.deepEqual(delegatedBody.arguments.external_artifact, reference);
    assert.equal(plan.provider_response_json, JSON.stringify({
      machine_state: { state: "succeeded", cleanup_state: "confirmed" }, result: { external_artifacts: [reference] },
    }));
    assert.equal(providerObservationWrites, 0,
      "artifact chunks must not replace terminal provider evidence or persist bytes");
  } finally {
    globalThis.fetch = originalFetch;
  }
});
