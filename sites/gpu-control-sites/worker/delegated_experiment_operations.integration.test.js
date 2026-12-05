import assert from "node:assert/strict";
import test from "node:test";
import { environment, worker } from "../test-support/worker_integration_fixtures.js";
import { callMcpTool } from "../test-support/mcp_tools_call.js";
import { maybeDelegateRunTool } from "./delegated_experiment_operations.js";
import { providerAdapterTestPlan } from "./provider_adapter_plan.fixture.test.js";
import { GOOGLE_COLAB_WORKLOAD } from "./retired_colab_history.js";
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
