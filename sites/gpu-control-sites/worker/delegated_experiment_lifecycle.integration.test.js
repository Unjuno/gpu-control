import assert from "node:assert/strict";
import test from "node:test";
import { storedPlan, environment, worker } from "../test-support/worker_integration_fixtures.js";
import { callMcpTool } from "../test-support/mcp_tools_call.js";
import { createHash } from "node:crypto";
import { canonicalJson } from "./canonical_json.js";
import { maybeDelegateRunTool } from "./delegated_experiment_operations.js";
import { providerAdapterTestPlan } from "./provider_adapter_plan.fixture.test.js";
import { WORKLOADS } from "./workload_registry.js";
import { GOOGLE_COLAB_WORKLOAD } from "./retired_colab_history.js";
import { reconcileProviderRuns } from "./run_reconciliation.js";
import { PROVIDER_TERMINAL_STATES } from "./provider_lifecycle_contract.js";

test("explicit reconciliation summary does not imply a scheduled background job", async () => {
  const env = { DB: { prepare(sql) { return { bind() { return { async first() {
    if (sql.includes("FROM gateway_delegated_plans")) return { id: "delegated-run", owner_id: "test-owner" };
    if (sql.includes("FROM runs r JOIN plans p")) return { id: "runpod-run", owner_id: "test-owner" };
    return null;
  } }; } }; } } };
  const result = await reconcileProviderRuns(env, "test-owner", {
    maybeDelegateRunTool: async () => ({ status: "pending", machine_state: { state: "running" } }),
    synchronizeRunpod: async () => ({ id: "runpod-run", state: "running", cleanup_state: "unknown" }),
  });

  assert.equal(result.status, "pending");
  assert.match(result.human_summary, /Delegated-provider and RunPod reconciliation completed/);
  assert.doesNotMatch(result.human_summary, /scheduled|background/i);
});

test("prepared delegated plans answer lifecycle reads locally without contacting a provider", async () => {
  const runId = "8".repeat(32);
  const now = Math.floor(Date.now() / 1000);
  const plan = {
    id: runId, owner_id: "test-owner", fingerprint: "a".repeat(64),
    workload: "orbitune-kaggle-100-step-v1", approved_plan_json: "{}",
    state: "prepared", created_at: now, expires_at: now + 300,
    provider_handle_json: null, provider_state: null, provider_response_json: null,
    updated_at: null,
  };
  const env = environment();
  env.PROVIDER_ADAPTER_URL = "https://unjuno--gpu-control-provider-adapter-provider-adapter-api.us-east.modal.run";
  env.PROVIDER_ADAPTER_KEY_ID = "sites-v1";
  env.PROVIDER_ADAPTER_HMAC_KEY_B64 = Buffer.alloc(32, 7).toString("base64");
  env.PROVIDER_ADAPTER_PROXY_TOKEN_ID = "wk-adaptertest123";
  env.PROVIDER_ADAPTER_PROXY_TOKEN_SECRET = "ws-adaptertestsecret123";
  env.DB.prepare = (sql) => ({
    bind() {
      return {
        async first() {
          if (sql.includes("FROM gateway_delegated_plans")) return plan;
          return null;
        },
        async run() { throw new Error(`unexpected write: ${sql}`); },
        async all() { return { results: [] }; },
      };
    },
  });
  const originalFetch = globalThis.fetch;
  let providerCalls = 0;
  globalThis.fetch = async () => { providerCalls += 1; throw new Error("provider must not be called"); };
  try {
    const status = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
    const statusValue = JSON.parse((await status.json()).result.content[0].text);
    assert.equal(statusValue.status, "ok");
    assert.equal(statusValue.machine_state.state, "prepared");
    assert.equal(statusValue.machine_state.provider_resource_created, false);
    assert.deepEqual(statusValue.next_allowed_actions, ["experiment_submit", "experiment_cancel"]);

    const result = await callMcpTool(worker, env, "test-owner", "experiment_result", { run_id: runId });
    const resultValue = JSON.parse((await result.json()).result.content[0].text);
    assert.equal(resultValue.status, "blocked");
    assert.equal(resultValue.blocking_reason, "RESULT_NOT_READY");
    assert.equal(providerCalls, 0);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("retired Colab result reads project the historical flattened envelope owner-locally", async () => {
  const runId = "9".repeat(32);
  const legacyResponse = {
    schema_version: 2, status: "ok", human_summary: "historical response",
    machine_state: {
      run_id: runId, provider: "google_colab", workload: GOOGLE_COLAB_WORKLOAD,
      state: "succeeded", cleanup_state: "confirmed", repository: "Unjuno/example-model",
      source_sha: "a".repeat(40), runtime_spec: { accelerator: "T4" },
      cost_classification: "QUOTA_UNKNOWN", known_cost_usd: null, max_cost_usd: null,
      compute_units_verified: false, positive_compute_units_verified: false,
      gpu_evidence: { name: "Tesla T4" }, metrics: { steps: 100 }, exit_code: 0,
      error_code: null, elapsed_seconds: 12, artifacts: [{ artifact_id: "model.zip" }],
      cleanup_state: "confirmed", runtime_deleted: true, network_egress: "unrestricted",
      private_data_allowed: false, provider_credentials_allowed: false,
      internal_future_field: "must not leak",
    },
    next_allowed_actions: [], blocking_reason: null,
  };
  const plan = {
    id: runId, owner_id: "test-owner", fingerprint: "b".repeat(64), workload: GOOGLE_COLAB_WORKLOAD,
    approved_plan_json: "{}", state: "submitted", created_at: 1, expires_at: 9999999999,
    provider_handle_json: null, provider_state: "succeeded",
    provider_response_json: JSON.stringify(legacyResponse), updated_at: 2,
    cancelled_at: null, terminal_at: 3, source_run_id: null, submit_attempted_at: 2,
  };
  const env = environment();
  env.DB.prepare = (sql) => ({ bind(...values) { return { async first() {
    if (sql.includes("gateway_delegated_plans")) {
      assert.deepEqual(values, ["test-owner", runId]);
      return plan;
    }
    if (sql.includes("p.provider='runpod_gpu'")) return null;
    throw new Error(`unexpected query: ${sql}`);
  } }; } });
  const originalFetch = globalThis.fetch;
  let providerCalls = 0;
  globalThis.fetch = async () => { providerCalls++; throw new Error("retired provider must not be called"); };
  try {
    const response = await maybeDelegateRunTool(env, "test-owner", "experiment_result", { run_id: runId });
    assert.equal(response.status, "ok");
    assert.equal(response.machine_state.cleanup_state, "confirmed");
    assert.equal(response.machine_state.result.state, "succeeded");
    assert.deepEqual(response.machine_state.result.metrics, { steps: 100 });
    assert.equal("internal_future_field" in response.machine_state.result, false);
    assert.equal("run_id" in response.machine_state.result, false);
    plan.provider_state = "running";
    plan.provider_response_json = JSON.stringify({ ...legacyResponse,
      machine_state: { ...legacyResponse.machine_state, state: "running", result: { metrics: { steps: 100 } } } });
    const activeStatus = await maybeDelegateRunTool(env, "test-owner", "experiment_status", { run_id: runId });
    assert.equal(activeStatus.machine_state.state, "running");
    assert.equal(activeStatus.machine_state.result_available, false,
      "cleanup evidence cannot make a result available before the provider reaches a terminal state");
    const activeResult = await maybeDelegateRunTool(env, "test-owner", "experiment_result", { run_id: runId });
    assert.equal(activeResult.status, "blocked");
    assert.equal(activeResult.blocking_reason, "RESULT_NOT_READY");
    assert.equal("result" in activeResult.machine_state, false);
    plan.provider_state = "succeeded";
    plan.provider_response_json = JSON.stringify({ ...legacyResponse,
      machine_state: { ...legacyResponse.machine_state, cleanup_state: "pending" } });
    const unclean = await maybeDelegateRunTool(env, "test-owner", "experiment_result", { run_id: runId });
    assert.equal(unclean.status, "blocked");
    assert.equal(unclean.blocking_reason, "CLEANUP_UNCONFIRMED");
    plan.provider_response_json = JSON.stringify({ ...legacyResponse,
      machine_state: { ...legacyResponse.machine_state, run_id: "0".repeat(32) } });
    const mismatched = await maybeDelegateRunTool(env, "test-owner", "experiment_result", { run_id: runId });
    assert.equal(mismatched.status, "blocked");
    assert.equal(mismatched.blocking_reason, "RESULT_NOT_READY");
    assert.equal(providerCalls, 0);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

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

test("prepared delegated cancellation uses a durable marker compatible with the deployed state constraint", async () => {
  const runId = "6".repeat(32);
  const now = Math.floor(Date.now() / 1000);
  const plan = { id: runId, owner_id: "test-owner", fingerprint: "a".repeat(64),
    workload: "orbitune-kaggle-100-step-v1", approved_plan_json: "{}", state: "prepared",
    created_at: now, expires_at: now + 300, provider_handle_json: null, provider_state: null,
    provider_response_json: null, updated_at: null, cancelled_at: null, submit_attempted_at: null };
  const env = environment();
  env.DB.prepare = (sql) => ({ bind() { return {
    async first() {
      if (sql.includes("FROM gateway_delegated_plans")) return plan;
      if (sql.includes("p.provider='runpod_gpu'")) return null;
      if (sql.includes("UPDATE gateway_delegated_plans SET cancelled_at")) {
        plan.cancelled_at = now;
        return { id: runId, cancelled_at: now };
      }
      throw new Error(`unexpected first query: ${sql}`);
    },
  }; } });
  const first = await callMcpTool(worker, env, "test-owner", "experiment_cancel", { run_id: runId });
  const cancelled = JSON.parse((await first.json()).result.content[0].text);
  assert.equal(cancelled.machine_state.state, "cancelled");
  assert.equal(plan.state, "prepared", "the persisted state stays within the deployed CHECK constraint");
  assert.equal(plan.cancelled_at, now);
  const status = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
  const observed = JSON.parse((await status.json()).result.content[0].text);
  assert.equal(observed.machine_state.state, "cancelled");
  assert.equal(observed.machine_state.provider_resource_created, false);
});

test("lost delegated submit response remains uncertain when the adapter has no recorded claim", async () => {
  const runId = "5".repeat(32);
  const approved = providerAdapterTestPlan();
  const plan = { id: runId, owner_id: "test-owner", fingerprint: "a".repeat(64), workload: approved.workload,
    approved_plan_json: JSON.stringify(approved), state: "submitted", created_at: 1, expires_at: 9999999999,
    provider_handle_json: null, provider_state: null, provider_response_json: null, updated_at: 2,
    cancelled_at: null, terminal_at: null, source_run_id: null, submit_attempted_at: 2 };
  const env = environment();
  env.PROVIDER_ADAPTER_URL = "https://unjuno--gpu-control-provider-adapter-provider-adapter-api.us-east.modal.run";
  env.PROVIDER_ADAPTER_KEY_ID = "sites-v1";
  env.PROVIDER_ADAPTER_HMAC_KEY_B64 = Buffer.alloc(32, 7).toString("base64");
  env.PROVIDER_ADAPTER_PROXY_TOKEN_ID = "wk-adaptertest123";
  env.PROVIDER_ADAPTER_PROXY_TOKEN_SECRET = "ws-adaptertestsecret123";
  env.DB.prepare = (sql) => ({ bind() { return { async first() {
    if (sql.includes("FROM gateway_delegated_plans")) return plan;
    if (sql.includes("p.provider='runpod_gpu'")) return null;
    throw new Error(`unexpected first query: ${sql}`);
  } }; } });
  const originalFetch = globalThis.fetch;
  let observed;
  globalThis.fetch = async (_url, init) => {
    observed = JSON.parse(init.body);
    return Response.json({ code: "provider_handle_mismatch" }, { status: 409 });
  };
  try {
    const result = await maybeDelegateRunTool(env, "test-owner", "experiment_status", { run_id: runId });
    assert.equal(observed.tool, "experiment_status");
    assert.equal(observed.arguments.provider_handle.transport, "modal_spawn_v1");
    assert.equal(result.status, "pending");
    assert.equal(result.machine_state.state, "uncertain");
    assert.equal(result.machine_state.provider_resource_created, "unknown");
    assert.equal(result.machine_state.cleanup_state, "unknown");
    assert.equal(result.blocking_reason, "SUBMISSION_OUTCOME_UNCONFIRMED");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("ZeroGPU status polls carry the existing run-scoped completion capability until a receipt is stored", async () => {
  const runId = "a".repeat(32);
  const fingerprint = "b".repeat(64);
  const requestId = `${runId}-${fingerprint.slice(0, 12)}`;
  const approved = providerAdapterTestPlan("huggingface_evaluation");
  const plan = {
    id: runId, owner_id: "test-owner", fingerprint, workload: approved.workload,
    approved_plan_json: JSON.stringify(approved), state: "submitted", created_at: 1,
    expires_at: 9999999999,
    provider_handle_json: JSON.stringify({ provider: "huggingface_space", run_id: runId,
      plan_fingerprint: fingerprint, request_id: requestId }),
    provider_state: "running", provider_response_json: null, updated_at: 2,
    cancelled_at: null, terminal_at: null, source_run_id: null, submit_attempted_at: 2,
    zero_gpu_request_id: requestId, zero_gpu_capability_sha256: "c".repeat(64),
    zero_gpu_capability_expires_at: Math.floor(Date.now() / 1000) + 600,
    zero_gpu_receipt_json: null,
  };
  const env = environment();
  env.PROVIDER_ADAPTER_URL = "https://unjuno--gpu-control-provider-adapter-provider-adapter-api.us-east.modal.run";
  env.PROVIDER_ADAPTER_KEY_ID = "sites-v1";
  env.PROVIDER_ADAPTER_HMAC_KEY_B64 = Buffer.alloc(32, 7).toString("base64");
  env.PROVIDER_ADAPTER_PROXY_TOKEN_ID = "wk-adaptertest123";
  env.PROVIDER_ADAPTER_PROXY_TOKEN_SECRET = "ws-adaptertestsecret123";
  env.DB.prepare = (sql) => ({ bind() { return { async first() {
    if (sql.includes("FROM gateway_delegated_plans")) return plan;
    if (sql.includes("p.provider='runpod_gpu'")) return null;
    throw new Error(`unexpected query: ${sql}`);
  } }; } });
  const originalFetch = globalThis.fetch;
  let observed;
  globalThis.fetch = async (_url, init) => {
    observed = JSON.parse(init.body);
    return Response.json({ code: "provider_state_unavailable" }, { status: 503 });
  };
  try {
    await assert.rejects(
      maybeDelegateRunTool(env, "test-owner", "experiment_status", { run_id: runId }),
      /GATEWAY_DELEGATION_PROVIDER_STATE_UNAVAILABLE/,
    );
    assert.equal(observed.tool, "experiment_status");
    assert.deepEqual(Object.keys(observed.arguments.zero_gpu_completion).sort(),
      ["capability", "expires_at", "request_id"]);
    assert.equal(observed.arguments.zero_gpu_completion.request_id, requestId);
    assert.match(observed.arguments.zero_gpu_completion.capability, /^[a-f0-9]{64}$/);
    assert.equal(observed.arguments.zero_gpu_completion.expires_at,
      plan.zero_gpu_capability_expires_at);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("native RunPod runs take precedence over stale delegated-plan shadows", async () => {
  const runId = "7".repeat(32);
  const env = environment();
  let delegatedPlanReads = 0;
  env.DB.prepare = (sql) => ({
    bind(...values) {
      return {
        async first() {
          if (sql.includes("gateway_delegated_plans")) return {
            id: runId, owner_id: "test-owner", state: "submitted",
            provider_handle_json: null,
          };
          if (sql.includes("FROM runs r") && sql.includes("p.provider='runpod_gpu'")) {
            assert.deepEqual(values, [runId, "test-owner"]);
            return { id: runId };
          }
          delegatedPlanReads += 1;
          return null;
        },
      };
    },
  });

  const delegated = await maybeDelegateRunTool(
    env, "test-owner", "experiment_status", { run_id: runId });
  assert.equal(delegated, null);
  assert.equal(delegatedPlanReads, 0);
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

test("explicit reconciliation advances one active delegated provider run", async () => {
  const runId = "6".repeat(32);
  const plan = {
    id: runId, owner_id: "test-owner", fingerprint: "a".repeat(64),
    workload: "orbitune-kaggle-100-step-v1",
    approved_plan_json: JSON.stringify({ runtime_seconds: 300 }), state: "submitted",
    provider_handle_json: JSON.stringify({ provider: "kaggle", run_id: runId,
      plan_fingerprint: "a".repeat(64), version: 7 }),
    provider_state: "running", provider_response_json: null,
  };
  const env = environment();
  env.PROVIDER_ADAPTER_URL = "https://unjuno--gpu-control-provider-adapter-provider-adapter-api.us-east.modal.run";
  env.PROVIDER_ADAPTER_KEY_ID = "sites-v1";
  env.PROVIDER_ADAPTER_HMAC_KEY_B64 = Buffer.alloc(32, 7).toString("base64");
  env.PROVIDER_ADAPTER_PROXY_TOKEN_ID = "wk-adaptertest123";
  env.PROVIDER_ADAPTER_PROXY_TOKEN_SECRET = "ws-adaptertestsecret123";
  env.DB.prepare = (sql) => ({
    bind(...values) {
      return {
        async first() {
          if (sql.includes("workload=? AND state='submitted'")) return null;
          if (sql.includes("WHERE owner_id=? AND state='submitted'")) {
            assert.deepEqual(values, ["test-owner", "orbitune-kaggle-100-step-v1",
              "orbitune-zero-gpu-eval-v1", "modal-gpu-vector-add-v1"]);
          }
          if (sql.includes("FROM gateway_delegated_plans")) return plan;
          if (sql.includes("LEFT JOIN provider_account_leases")) {
            assert.deepEqual(values, ["test-owner", ...PROVIDER_TERMINAL_STATES, ...PROVIDER_TERMINAL_STATES]);
            return null;
          }
          if (sql.includes("p.provider='runpod_gpu'")) return null;
          throw new Error(`unexpected first query: ${sql}`);
        },
        async run() {
          if (sql.includes("UPDATE gateway_delegated_plans")) return { meta: { changes: 1 } };
          throw new Error(`unexpected write: ${sql}`);
        },
      };
    },
  });
  const originalFetch = globalThis.fetch;
  let request;
  globalThis.fetch = async (_url, options) => {
    request = JSON.parse(options.body);
    return new Response(JSON.stringify({ schema_version: 2, status: "pending",
      human_summary: "Provider remains active.", next_allowed_actions: ["experiment_status"],
      blocking_reason: null, machine_state: { run_id: runId, state: "running",
        provider: "kaggle", provider_handle: request.arguments.provider_handle } }),
    { status: 200, headers: { "content-type": "application/json" } });
  };
  try {
    const response = await callMcpTool(worker, env, "test-owner", "experiment_reconcile", {});
    assert.equal(response.status, 200, await response.clone().text());
    const body = await response.json();
    assert.ok(body.result, JSON.stringify(body));
    const value = JSON.parse(body.result.content[0].text);
    assert.equal(value.status, "pending", JSON.stringify(value));
    assert.match(value.human_summary, /Provider reconciliation completed/);
    assert.equal(request.tool, "experiment_status");
    assert.equal(request.arguments.run_id, runId);
    assert.equal(request.arguments.runtime_seconds, 300);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("provider adapter submit retries reuse one owner-bound ChatGPT authorization", async () => {
  const plans = new Map();
  const authorizations = new Map();
  const freePolicyAuthorizations = new Map();
  const delegatedBodies = [];
  const runId = "9".repeat(32);
  const gatewayPlan = providerAdapterTestPlan();
  const fingerprint = createHash("sha256").update(canonicalJson(gatewayPlan)).digest("hex");
  const env = environment();
  env.PROVIDER_ADAPTER_URL = "https://unjuno--gpu-control-provider-adapter-provider-adapter-api.us-east.modal.run";
  env.PROVIDER_ADAPTER_KEY_ID = "sites-v1";
  env.PROVIDER_ADAPTER_HMAC_KEY_B64 = Buffer.alloc(32, 7).toString("base64");
  env.PROVIDER_ADAPTER_PROXY_TOKEN_ID = "wk-adaptertest123";
  env.PROVIDER_ADAPTER_PROXY_TOKEN_SECRET = "ws-adaptertestsecret123";
  env.DB.prepare = (sql) => ({
    bind(...values) {
      return {
        async run() {
          if (sql.includes("INSERT OR IGNORE INTO gateway_delegated_plans")) {
            const [id, owner, idempotencyKey, storedFingerprint, workload, approvedPlanJson, createdAt, expiresAt] = values;
            if (![...plans.values()].some((row) => row.owner_id === owner && row.idempotency_key === idempotencyKey)) {
              plans.set(`${owner}:${id}`, { id, owner_id: owner, idempotency_key: idempotencyKey,
                fingerprint: storedFingerprint, workload, approved_plan_json: approvedPlanJson,
                state: "prepared", created_at: createdAt, expires_at: expiresAt });
            }
            return { meta: { changes: 1 } };
          }
          if (sql.includes("INSERT OR IGNORE INTO gateway_delegated_authorizations")) {
            const [authorizationId, authorizedAt, expiresAt, consumedAt, owner, id, storedFingerprint] = values;
            const key = `${owner}:${id}`;
            if (!authorizations.has(key)) authorizations.set(key, { authorization_id: authorizationId,
              authorization_source: "chatgpt_mcp_write_confirmation", authorized_at: authorizedAt,
              expires_at: expiresAt, consumed_at: consumedAt, fingerprint: storedFingerprint });
            return { meta: { changes: 1 } };
          }
          if (sql.includes("INSERT OR IGNORE INTO provider_free_run_authorizations")) {
            const [id, storedFingerprint, createdAt, provider] = values;
            if (!freePolicyAuthorizations.has(id)) freePolicyAuthorizations.set(id, {
              provider, plan_fingerprint: storedFingerprint, authorized_microusd: 0, created_at: createdAt,
            });
            return { meta: { changes: 1 } };
          }
          if (sql.includes("SET provider_handle_json=COALESCE")) {
            const [handleJson, providerState, responseJson, updatedAt, owner, id] = values;
            Object.assign(plans.get(`${owner}:${id}`), {
              provider_handle_json: handleJson,
              provider_state: providerState,
              provider_response_json: responseJson,
              updated_at: updatedAt,
            });
            return { meta: { changes: 1 } };
          }
          throw new Error(`unexpected run query: ${sql}`);
        },
        async first() {
          if (sql.includes("UPDATE gateway_delegated_plans") && sql.includes("RETURNING id")) {
            const [attemptAt, updatedAt, owner, id] = values;
            const row = plans.get(`${owner}:${id}`);
            if (!row || row.state !== "prepared" || row.cancelled_at) return null;
            row.state = "submitted";
            row.submit_attempted_at = attemptAt;
            row.updated_at = updatedAt;
            return { id };
          }
          if (sql.includes("gateway_delegated_plans") && sql.includes("idempotency_key=?")) {
            const [owner, idempotencyKey] = values;
            return [...plans.values()].find((row) => row.owner_id === owner && row.idempotency_key === idempotencyKey) || null;
          }
          if (sql.includes("gateway_delegated_plans")) return plans.get(`${values[0]}:${values[1]}`) || null;
          if (sql.includes("gateway_delegated_authorizations")) return authorizations.get(`${values[0]}:${values[1]}`) || null;
          if (sql.includes("provider_free_run_authorizations")) return freePolicyAuthorizations.get(values[0]) || null;
          return null;
        },
        async all() {
          if (sql.includes("FROM gateway_delegated_plans")) {
            const owner = values[1];
            return { results: [...plans.values()].filter((row) => row.owner_id === owner).map((row) => ({
              run_id: row.id, plan_state: row.state, provider_state: row.provider_state,
              projected_state: row.submit_attempted_at && !row.provider_state ? "uncertain" : row.provider_state || "queued",
              created_at: row.created_at, updated_at: row.updated_at || row.created_at,
              workload: row.workload, approved_plan_json: row.approved_plan_json,
            })) };
          }
          return { results: [] };
        },
      };
    },
  });
  const originalFetch = globalThis.fetch;
  let submitCalls = 0;
  globalThis.fetch = async (_url, options) => {
    const body = JSON.parse(options.body);
    delegatedBodies.push(body);
    if (body.tool === "experiment_prepare") return new Response(JSON.stringify({ schema_version: 2, status: "ok",
      human_summary: "Prepared registered Kaggle workload.", next_allowed_actions: ["experiment_submit"], blocking_reason: null,
      machine_state: { run_id: runId, plan_fingerprint: fingerprint }, approved_plan: gatewayPlan }),
    { status: 200, headers: { "content-type": "application/json" } });
    if (body.tool === "experiment_list") return new Response(JSON.stringify({ schema_version: 2, status: "ok",
      human_summary: "Listed.", machine_state: { count: 1 }, next_allowed_actions: [], blocking_reason: null,
      experiments: [{ run_id: runId, state: "queued", provider: "kaggle" }] }),
    { status: 200, headers: { "content-type": "application/json" } });
    if (body.tool === "experiment_status") return new Response(JSON.stringify({ schema_version: 2, status: "blocked",
      human_summary: "Stalled.", next_allowed_actions: ["experiment_status"],
      blocking_reason: "PROVIDER_DEADLINE_EXCEEDED_CLEANUP_UNCONFIRMED",
      machine_state: { run_id: runId, state: "running", provider: "kaggle",
        provider_handle: body.arguments.provider_handle } }),
    { status: 200, headers: { "content-type": "application/json" } });
    submitCalls++;
    if (submitCalls === 1) throw new TypeError("lost response");
    return new Response(JSON.stringify({ schema_version: 2, status: "pending", human_summary: "Queued.",
      next_allowed_actions: ["experiment_status"], blocking_reason: null,
      machine_state: { run_id: runId, state: "queued",
        provider_handle: { provider: "kaggle", run_id: runId, version: 7 } } }),
    { status: 200, headers: { "content-type": "application/json" } });
  };
  try {
    const prepareArgs = { workload: WORKLOADS.kaggle_training.id,
      repository: WORKLOADS.kaggle_training.repository,
      commit: WORKLOADS.kaggle_training.source_sha, parameters: {}, runtime_seconds: 300,
      max_cost_usd: "0.00", idempotency_key: "kaggle-retry-001" };
    const prepared = await callMcpTool(worker, env, "test-owner", "experiment_prepare", prepareArgs);
    const preparedValue = JSON.parse((await prepared.json()).result.content[0].text);
    assert.equal(preparedValue.provider_approved_plan.workload, "orbitune-kaggle-100-step-v1");
    assert.equal(preparedValue.authorization_validity_seconds, 600);
    const storedPlan = plans.get(`test-owner:${runId}`);
    assert.equal(storedPlan.expires_at - storedPlan.created_at, 600);
    const delegatedPrepare = delegatedBodies.find((body) => body.tool === "experiment_prepare");
    assert.equal(delegatedPrepare.arguments.max_cost_usd, "0");
    const submit = { run_id: runId, plan_fingerprint: fingerprint, provider_approved_plan: gatewayPlan };
    const lost = await callMcpTool(worker, env, "test-owner", "experiment_submit", submit);
    assert.equal(JSON.parse((await lost.json()).result.content[0].text).error, "PROVIDER_ADAPTER_UNAVAILABLE");
    assert.equal(plans.get(`test-owner:${runId}`).state, "submitted",
      "the durable local submit claim is written before the adapter call");
    const recoveredStatus = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
    const recoveredStatusValue = JSON.parse((await recoveredStatus.json()).result.content[0].text);
    assert.equal(recoveredStatusValue.machine_state.state, "running");
    assert.equal(delegatedBodies.at(-1).tool, "experiment_status");
    assert.equal(delegatedBodies.at(-1).arguments.provider_handle.transport, "modal_spawn_v1");
    const retried = await callMcpTool(worker, env, "test-owner", "experiment_submit", submit);
    const retriedValue = JSON.parse((await retried.json()).result.content[0].text);
    assert.equal(retriedValue.machine_state.state, "running",
      "a repeated submit cannot regress the persisted running observation");
    assert.equal(retriedValue.machine_state.provider_handle, undefined);
    assert.equal(plans.get(`test-owner:${runId}`).provider_handle_json,
      canonicalJson({ provider: "kaggle", run_id: runId, version: 7 }));
    const submits = delegatedBodies.filter((body) => body.tool === "experiment_submit");
    assert.equal(submits.length, 2);
    assert.equal(submits[0].arguments.authorization.authorization_id,
      submits[1].arguments.authorization.authorization_id);
    assert.equal(authorizations.size, 1);
    assert.equal(freePolicyAuthorizations.size, 1);
    assert.equal(freePolicyAuthorizations.get(runId).authorized_microusd, 0);
    const status = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
    const statusValue = JSON.parse((await status.json()).result.content[0].text);
    assert.equal(statusValue.blocking_reason, "PROVIDER_DEADLINE_EXCEEDED_CLEANUP_UNCONFIRMED");
    const delegatedStatus = delegatedBodies.find((body) => body.tool === "experiment_status");
    assert.equal(delegatedStatus.arguments.runtime_seconds, 300);
    const listed = await callMcpTool(worker, env, "test-owner", "experiment_list", {});
    const listedValue = JSON.parse((await listed.json()).result.content[0].text);
    assert.equal(listedValue.error, undefined, JSON.stringify(listedValue));
    assert.equal(listedValue.machine_state.provider_adapter.configured, true);
    assert.equal(listedValue.machine_state.experiments[0].run_id, runId);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
