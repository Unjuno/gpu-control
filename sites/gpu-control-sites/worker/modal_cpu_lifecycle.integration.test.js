import assert from "node:assert/strict";
import test from "node:test";
import {
  imageDigest,
  sourceSha,
  modalApiUrl,
  approvedPlan,
  submitArgs,
  environment,
  worker
} from "../test-support/worker_integration_fixtures.js";
import { callMcpTool } from "../test-support/mcp_tools_call.js";
import { createHash } from "node:crypto";
import { canonicalJson } from "./canonical_json.js";

test("stores a bounded Modal exit-code diagnostic without exposing provider stderr", async () => {
  const runId = "f".repeat(32);
  const current = { id: runId, state: "running", created_at: 10, updated_at: 11,
    result_json: null, failure_code: null, cleanup_state: "pending", cancel_requested: 0,
    result_artifact_id: null, result_artifact_sha256: null, result_artifact_size: null,
    lease_id: null, workload: "tiny-stories-inference-v1", repository: "Unjuno/gpu-control",
    source_sha: "b".repeat(40), image_digest: `sha256:${"a".repeat(64)}`,
    parameters_json: JSON.stringify({ prompt: "Once", max_new_tokens: 1, seed: 1 }),
    fingerprint: "c".repeat(64), runtime_seconds: 10, idempotency_key: "diagnostic-test", provider: "modal_cpu" };
  const env = environment();
  env.MODAL_API_URL = modalApiUrl;
  env.MODAL_PROXY_TOKEN_ID = `wk-${"t".repeat(16)}`;
  env.MODAL_PROXY_TOKEN_SECRET = `ws-${"s".repeat(16)}`;
  env.MODAL_WORKLOAD_IMAGE_FINGERPRINT = "d".repeat(64);
  env.BUCKET = { put: async () => {} };
  env.DB.prepare = (sql) => ({ bind(...values) { return {
    async first() {
      if (sql.includes("FROM runs r JOIN plans p")) return { ...current };
      throw new Error(`unexpected D1 first query: ${sql}`);
    },
    async run() {
      if (sql.includes("modal_status_check_limits")) return { meta: { changes: 1 } };
      if (sql.startsWith("UPDATE runs SET lease_id=")) {
        current.lease_id = values[0];
        return { success: true };
      }
      if (sql.includes("SET state='failed', failure_code=?")) {
        [current.failure_code, current.updated_at] = values;
        current.state = "failed";
        current.cleanup_state = "confirmed";
        return { success: true };
      }
      throw new Error(`unexpected D1 write query: ${sql}`);
    },
  }; } });

  let diagnosticCode = "PREFLIGHT_RETURN_LINE_76";
  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => Response.json({ state: "failed", exit_code: 2,
      diagnostic_code: diagnosticCode,
      stderr: "private-provider-diagnostic-must-not-leak", sandbox_id: "sb-failed",
      cleanup_state: "confirmed" });
    const response = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
    const rpc = await response.json();
    const result = JSON.parse(rpc.result.content[0].text);
    assert.equal(result.machine_state.state, "failed");
    assert.equal(result.machine_state.failure_code, "MODAL_WORKLOAD_EXIT_2_PREFLIGHT_RETURN_LINE_76");
    assert.equal(result.machine_state.cleanup_state, "confirmed");
    assert.doesNotMatch(JSON.stringify(result), /private-provider-diagnostic-must-not-leak/);

    current.state = "running";
    current.failure_code = null;
    diagnosticCode = "PREFLIGHT_SYSTEM_EXIT_2";
    const fallbackResponse = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
    const fallbackRpc = await fallbackResponse.json();
    const fallbackResult = JSON.parse(fallbackRpc.result.content[0].text);
    assert.equal(fallbackResult.machine_state.failure_code, "MODAL_WORKLOAD_EXIT_2_PREFLIGHT_SYSTEM_EXIT_2");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("does not persist a successful result from a different Modal image fingerprint", async () => {
  const runId = "7".repeat(32);
  const expectedFingerprint = "d".repeat(64);
  const row = { id: runId, state: "running", created_at: 10, updated_at: 11,
    result_json: null, failure_code: null, cleanup_state: "pending", cancel_requested: 0,
    result_artifact_id: null, result_artifact_sha256: null, result_artifact_size: null,
    lease_id: null, workload: "tiny-stories-inference-v1", repository: "Unjuno/gpu-control",
    source_sha: sourceSha, image_digest: imageDigest,
    parameters_json: JSON.stringify({ prompt: "Once", max_new_tokens: 1, seed: 1 }),
    fingerprint: "c".repeat(64), runtime_seconds: 10, idempotency_key: "fingerprint-mismatch", provider: "modal_cpu" };
  const env = environment({ admission: "true" });
  env.MODAL_API_URL = modalApiUrl;
  env.MODAL_PROXY_TOKEN_ID = `wk-${"t".repeat(16)}`;
  env.MODAL_PROXY_TOKEN_SECRET = `ws-${"s".repeat(16)}`;
  env.MODAL_WORKLOAD_IMAGE_FINGERPRINT = expectedFingerprint;
  let artifactWrites = 0;
  env.BUCKET = { put: async () => { artifactWrites++; } };
  env.DB.prepare = (sql) => ({ bind(...values) { return {
    async first() {
      if (sql.includes("FROM runs r JOIN plans p")) return { ...row };
      throw new Error(`unexpected D1 first query: ${sql}`);
    },
    async run() {
      if (sql.includes("modal_status_check_limits")) return { meta: { changes: 1 } };
      if (sql.startsWith("UPDATE runs SET lease_id=")) return { meta: { changes: 1 } };
      if (sql.includes("MODAL_IMAGE_FINGERPRINT_MISMATCH")) {
        row.state = "failed";
        row.failure_code = "MODAL_IMAGE_FINGERPRINT_MISMATCH";
        row.cleanup_state = "confirmed";
        return { meta: { changes: 1 } };
      }
      throw new Error(`unexpected D1 write query: ${sql}`);
    },
  }; } });

  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => Response.json({ state: "succeeded", cleanup_state: "confirmed",
      sandbox_id: "sb-mismatched-image", image_fingerprint: "e".repeat(64), result: { status: "passed" } });
    const response = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
    const result = JSON.parse((await response.json()).result.content[0].text);
    assert.equal(result.machine_state.state, "failed");
    assert.equal(result.machine_state.failure_code, "MODAL_IMAGE_FINGERPRINT_MISMATCH");
    assert.equal(result.machine_state.cleanup_state, "confirmed");
    assert.equal(artifactWrites, 0);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("lost Modal submit response is reconciled without creating a duplicate Sandbox", async () => {
  const runId = "9".repeat(32);
  const plan = { id: runId, owner_id: "test-owner", state: "prepared", expires_at: Math.floor(Date.now() / 1000) + 300,
    fingerprint: "c".repeat(64), image_digest: imageDigest, workload: "tiny-stories-inference-v1",
    repository: "Unjuno/gpu-control", source_sha: sourceSha, provider: "modal_cpu",
    parameters_json: JSON.stringify({ prompt: "Once", max_new_tokens: 1, seed: 1 }), runtime_seconds: 10, max_cost_usd: "0.01" };
  let current = null;
  const authorization = { id: "d".repeat(32), fingerprint: plan.fingerprint,
    expires_at: Math.floor(Date.now() / 1000) + 300, consumed_at: null };
  let healthBudgetUsed = false;
  let planHealthUsed = false;
  let providerBudgetReserved = false;
  const env = environment({ admission: "true" });
  env.MODAL_API_URL = modalApiUrl;
  env.MODAL_PROXY_TOKEN_ID = `wk-${"t".repeat(16)}`;
  env.MODAL_PROXY_TOKEN_SECRET = `ws-${"s".repeat(16)}`;
  env.MODAL_WORKLOAD_IMAGE_FINGERPRINT = "d".repeat(64);
  env.BUCKET = { put: async () => {} };
  env.DB.batch = async () => {
    assert.equal(plan.state, "prepared");
    assert.equal(authorization.consumed_at, null);
    authorization.consumed_at = Math.floor(Date.now() / 1000);
    plan.state = "queued";
    current = { id: runId, state: "queued", cancel_requested: 0, cleanup_state: "pending", lease_id: null,
      created_at: Math.floor(Date.now() / 1000), updated_at: Math.floor(Date.now() / 1000) };
  };
  env.DB.prepare = (sql) => ({ bind(...values) { return {
    async first() {
      if (sql.startsWith("SELECT id, state, created_at FROM runs WHERE owner_id=?")) return current ? { id: current.id, state: current.state, created_at: current.created_at } : null;
      if (sql.includes("SELECT ready FROM modal_authorized_health_checks")) return { ready: 1 };
      if (sql.includes("FROM plans WHERE id=?")) return plan;
      if (sql.includes("FROM human_authorizations")) return { ...authorization };
      if (sql.includes("FROM provider_budget_reservations WHERE run_id=?")) return providerBudgetReserved
        ? { provider: "modal_cpu", period_key: new Date().toISOString().slice(0, 7), reserved_microusd: 10000 }
        : null;
      if (sql.includes("FROM runs r JOIN plans p")) return current ? { ...plan, ...current } : null;
      if (sql.startsWith("SELECT state, created_at, updated_at, cleanup_state, failure_code FROM runs")) return current;
      throw new Error(`unexpected D1 first query: ${sql}`);
    },
    async run() {
      if (sql.includes("modal_status_check_limits")) return { meta: { changes: 1 } };
      if (sql.includes("UPDATE modal_authorized_health_checks")) return { meta: { changes: 1 } };
      if (sql.includes("modal_health_check_limits")) {
        if (healthBudgetUsed) return { meta: { changes: 0 } };
        healthBudgetUsed = true;
        return { meta: { changes: 1 } };
      }
      if (sql.includes("modal_authorized_health_checks")) {
        if (planHealthUsed) return { meta: { changes: 0 } };
        planHealthUsed = true;
        return { meta: { changes: 1 } };
      }
      if (sql.includes("INSERT INTO provider_budget_reservations")) {
        providerBudgetReserved = true;
        return { meta: { changes: 1 } };
      }
      if (sql.startsWith("UPDATE runs SET state='running'")) {
        current.state = "running";
        current.updated_at = values[1];
        return { success: true };
      }
      if (sql.startsWith("UPDATE runs SET lease_id=")) {
        current.lease_id = values[0];
        return { success: true };
      }
      throw new Error(`unexpected D1 write query: ${sql}`);
    },
  }; } });

  const originalFetch = globalThis.fetch;
  let statusChecks = 0;
  let submitCalls = 0;
  let healthChecks = 0;
  try {
    globalThis.fetch = async (url) => {
      const requestUrl = String(url);
      if (requestUrl.endsWith("/v1/health")) {
        healthChecks++;
        return Response.json({ ready: true, provider: "modal_cpu", workload: "tiny-stories-inference-v1",
          source_sha: sourceSha, registered_image_digest: imageDigest,
          image_fingerprint: env.MODAL_WORKLOAD_IMAGE_FINGERPRINT, max_runtime_seconds: 30 });
      }
      if (requestUrl.endsWith(`/v1/runs/${runId}/submit`)) {
        submitCalls++;
        throw new TypeError("response lost after provider accepted the request");
      }
      if (requestUrl.endsWith(`/v1/runs/${runId}/status`)) {
        statusChecks++;
        if (statusChecks === 1) return Response.json({ detail: "Sandbox not found" }, { status: 404 });
        return Response.json({ state: "running", sandbox_id: "sb-existing", cleanup_state: "pending" });
      }
      throw new Error(`unexpected provider request: ${requestUrl}`);
    };

    const submitResponse = await callMcpTool(worker, env, "test-owner", "experiment_submit", {
      ...submitArgs(runId, plan.fingerprint, approvedPlan({ prompt: "Once" })),
    });
    const submitRpc = await submitResponse.json();
    assert.equal(submitRpc.result.isError, true, "the lost provider response is reported as an error");
    assert.equal(current.state, "running", "the durable run reservation survives the lost response");

    const originalNow = Date.now;
    for (let attempt = 0; attempt < 2; attempt++) {
      Date.now = attempt === 0 ? originalNow : () => originalNow() + 4000;
      const response = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
      const rpc = await response.json();
      const result = JSON.parse(rpc.result.content[0].text);
      assert.equal(rpc.result.isError, false, rpc.result.content[0].text);
      assert.equal(result.machine_state.state, "running");
    }
    Date.now = originalNow;
  } finally {
    globalThis.fetch = originalFetch;
  }
  assert.equal(statusChecks, 2, "repeated status checks reconcile the same reserved run");
  assert.equal(submitCalls, 1, "a lost submit response is never blindly retried");
  assert.equal(healthChecks, 0, "submit reuses a successful one-use health result instead of billing a duplicate check");
  assert.equal(current.state, "running", "the reconciled Sandbox retains the occupied slot");
  assert.equal(current.lease_id, "sb-existing", "the later provider lookup reconnects the original Sandbox");
});

test("Modal status timeout preserves the recoverable running state without claiming cleanup", async () => {
  const runId = "6".repeat(32);
  const current = { id: runId, state: "running", created_at: 10, updated_at: 11,
    lease_expires_at: 1000, result_json: null, failure_code: null, cleanup_state: "pending",
    cleanup_receipt_json: null, cancel_requested: 0, result_artifact_id: null,
    result_artifact_sha256: null, result_artifact_size: null, lease_id: "sb-existing",
    workload: "tiny-stories-inference-v1", repository: "Unjuno/gpu-control", source_sha: sourceSha,
    image_digest: imageDigest, parameters_json: JSON.stringify({ prompt: "Once", max_new_tokens: 1, seed: 1 }),
    fingerprint: "c".repeat(64), runtime_seconds: 30, provider: "modal_cpu" };
  const env = environment();
  env.MODAL_API_URL = modalApiUrl;
  env.MODAL_PROXY_TOKEN_ID = `wk-${"t".repeat(16)}`;
  env.MODAL_PROXY_TOKEN_SECRET = `ws-${"s".repeat(16)}`;
  env.MODAL_WORKLOAD_IMAGE_FINGERPRINT = "d".repeat(64);
  env.BUCKET = { put: async () => {} };
  let stateWrites = 0;
  env.DB.prepare = (sql) => ({ bind() { return {
    async first() {
      if (sql.includes("FROM runs r JOIN plans p")) return { ...current };
      throw new Error(`unexpected D1 first query: ${sql}`);
    },
    async run() {
      if (sql.includes("modal_status_check_limits")) return { meta: { changes: 1 } };
      stateWrites++;
      throw new Error(`unexpected D1 state write after provider timeout: ${sql}`);
    },
  }; } });

  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => { throw new DOMException("request timed out", "AbortError"); };
    const response = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
    const rpc = await response.json();
    assert.equal(rpc.result.isError, true);
    assert.deepEqual(JSON.parse(rpc.result.content[0].text), { error: "INTERNAL_ERROR" },
      "provider timeout details must not escape through the public tool response");
    assert.equal(current.state, "running");
    assert.equal(current.cleanup_state, "pending");
    assert.equal(current.failure_code, null);
    assert.equal(stateWrites, 0, "an observation timeout must not invent a terminal state or cleanup receipt");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("persistent Modal not-found releases a stale run slot only after the recovery horizon", async () => {
  const runId = "8".repeat(32);
  const leaseExpiresAt = 1000;
  const current = { id: runId, state: "running", created_at: 900, updated_at: 901,
    lease_expires_at: leaseExpiresAt, result_json: null, failure_code: null, cleanup_state: "pending",
    cleanup_receipt_json: null, cancel_requested: 0, result_artifact_id: null,
    result_artifact_sha256: null, result_artifact_size: null, lease_id: null,
    workload: "tiny-stories-inference-v1", repository: "Unjuno/gpu-control", source_sha: sourceSha,
    image_digest: imageDigest, parameters_json: JSON.stringify({ prompt: "Once", max_new_tokens: 1, seed: 1 }),
    fingerprint: "c".repeat(64), runtime_seconds: 30, provider: "modal_cpu" };
  const env = environment();
  env.MODAL_API_URL = modalApiUrl;
  env.MODAL_PROXY_TOKEN_ID = `wk-${"t".repeat(16)}`;
  env.MODAL_PROXY_TOKEN_SECRET = `ws-${"s".repeat(16)}`;
  env.MODAL_WORKLOAD_IMAGE_FINGERPRINT = "d".repeat(64);
  env.BUCKET = { put: async () => {} };
  env.DB.prepare = (sql) => ({ bind(...values) { return {
    async first() {
      if (sql.includes("FROM runs r JOIN plans p")) return { ...current };
      if (sql.startsWith("SELECT state, created_at, updated_at, cleanup_state, failure_code FROM runs")) return { ...current };
      throw new Error(`unexpected D1 first query: ${sql}`);
    },
    async run() {
      if (sql.includes("modal_status_check_limits")) return { meta: { changes: 1 } };
      if (sql.includes("MODAL_SANDBOX_ABSENT_AFTER_RECOVERY_GRACE")) {
        assert.equal(values[4], leaseExpiresAt, "the update is fenced to the observed lease generation");
        current.state = "failed";
        current.failure_code = "MODAL_SANDBOX_ABSENT_AFTER_RECOVERY_GRACE";
        current.cleanup_state = "confirmed";
        current.cleanup_receipt_json = values[0];
        current.updated_at = values[1];
        return { meta: { changes: 1 } };
      }
      throw new Error(`unexpected D1 write query: ${sql}`);
    },
  }; } });

  const originalFetch = globalThis.fetch;
  const originalNow = Date.now;
  try {
    globalThis.fetch = async () => Response.json({ state: "not_found", cleanup_state: "unknown" }, { status: 404 });
    Date.now = () => (leaseExpiresAt + 300 - 1) * 1000;
    const earlyResponse = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
    const early = JSON.parse((await earlyResponse.json()).result.content[0].text);
    assert.equal(early.machine_state.state, "running");
    assert.equal(early.machine_state.cleanup_state, "pending");

    Date.now = () => (leaseExpiresAt + 300) * 1000;
    const recoveredResponse = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
    const recovered = JSON.parse((await recoveredResponse.json()).result.content[0].text);
    assert.equal(recovered.machine_state.state, "failed");
    assert.equal(recovered.machine_state.failure_code, "MODAL_SANDBOX_ABSENT_AFTER_RECOVERY_GRACE");
    assert.equal(recovered.machine_state.cleanup_state, "confirmed");
    assert.equal(JSON.parse(current.cleanup_receipt_json).evidence, "modal_named_sandbox_absent_after_bounded_lifetime");
  } finally {
    globalThis.fetch = originalFetch;
    Date.now = originalNow;
  }
});

test("retries Modal result persistence after an R2 or D1 write failure", async () => {
  const runId = "e".repeat(32);
  const fingerprint = "f".repeat(64);
  const parameters = { prompt: "Once", max_new_tokens: 1, seed: 1 };
  const checks = ["source_identity_present", "parameter_bounds", "model_digest_verified", "inference_completed",
    "non_root", "no_secret_environment", "no_docker_socket", "read_only_rootfs", "network_disabled"];
  const metrics = { model_id: "karpathy/tinyllamas@0bd21da7698eaf29a0d7de3992de8a46ef624add/stories15M.bin",
    model_sha256: "cd590644d963867a2b6e5a1107f51fad663c41d79c149fbecbbb1f95fa81f49a",
    max_new_tokens: 1, seed: 1, generated_text: "A", generated_tokens: 1, prompt_sha256: "1".repeat(64) };
  const resultCore = { schema_version: 1, run_id: runId, source_sha: sourceSha, plan_fingerprint: fingerprint,
    check: "tiny-stories-inference-v1", status: "passed", gpu_used: false, checks, metrics };
  const result = { ...resultCore,
    checksum: createHash("sha256").update(canonicalJson({ run_id: runId, source_sha: sourceSha,
      plan_fingerprint: fingerprint, metrics })).digest("hex") };
  const joined = { id: runId, state: "running", cancel_requested: 0, workload: "tiny-stories-inference-v1",
    repository: "Unjuno/gpu-control", source_sha: sourceSha, image_digest: imageDigest, fingerprint,
    parameters_json: JSON.stringify(parameters), runtime_seconds: 10, lease_id: null, provider: "modal_cpu" };

  for (const fault of ["r2", "d1", "cancel-race"]) {
    const env = environment({ admission: "true" });
    env.MODAL_API_URL = modalApiUrl;
    env.MODAL_PROXY_TOKEN_ID = `wk-${"t".repeat(16)}`;
    env.MODAL_PROXY_TOKEN_SECRET = `ws-${"s".repeat(16)}`;
    env.MODAL_WORKLOAD_IMAGE_FINGERPRINT = "a".repeat(64);
    let bucketWrites = 0;
    let bucketDeletes = 0;
    env.BUCKET = { put: async () => {
      if (fault === "r2" && bucketWrites++ === 0) throw new Error("injected R2 write failure");
      if (fault === "d1" || fault === "cancel-race") bucketWrites++;
      if (fault === "cancel-race") current.cancel_requested = 1;
      return {};
    }, delete: async () => { bucketDeletes++; } };
    let finalizeWrites = 0;
    const current = { ...joined };
    env.DB.prepare = (sql) => ({ bind(...values) {
      return {
        async first() {
          if (sql.includes("FROM runs r JOIN plans p")) return { ...current };
          if (sql.startsWith("SELECT state, cancel_requested FROM runs")) return { ...current };
          throw new Error(`unexpected D1 first query: ${sql}`);
        },
        async run() {
          if (sql.includes("modal_status_check_limits")) return { meta: { changes: 1 } };
          if (sql.startsWith("UPDATE runs SET lease_id=")) {
            current.lease_id = values[0];
            return { success: true };
          }
          if (sql.startsWith("UPDATE runs SET state='succeeded'")) {
            if (fault === "d1" && finalizeWrites++ === 0) throw new Error("injected D1 finalize failure");
            if (fault === "cancel-race") return { success: true, meta: { changes: 0 } };
            current.state = "succeeded";
            current.result_json = values[0];
            current.result_artifact_id = values[1];
            current.result_artifact_sha256 = values[2];
            current.result_artifact_size = values[3];
            current.cleanup_state = "confirmed";
            return { success: true, meta: { changes: 1 } };
          }
          throw new Error(`unexpected D1 write query: ${sql}`);
        },
      };
    } });

    const originalFetch = globalThis.fetch;
    let providerReads = 0;
    try {
      globalThis.fetch = async (url, init) => {
        assert.match(String(url), new RegExp(`/v1/runs/${runId}/status$`));
        assert.equal(new Headers(init.headers).get("authorization"),
          `Bearer ${env.MODAL_PROXY_TOKEN_ID}.${env.MODAL_PROXY_TOKEN_SECRET}`);
        assert.equal(new Headers(init.headers).get("modal-key"), null);
        assert.equal(new Headers(init.headers).get("modal-secret"), null);
        providerReads++;
        return Response.json({ state: "succeeded", cleanup_state: "confirmed", sandbox_id: "sb-terminal",
          image_fingerprint: env.MODAL_WORKLOAD_IMAGE_FINGERPRINT, result });
      };
      const firstResponse = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
      const firstRpc = await firstResponse.json();
      if (fault === "cancel-race") {
        assert.equal(firstRpc.result.isError, false);
        const state = JSON.parse(firstRpc.result.content[0].text);
        assert.equal(state.machine_state.state, "running");
        assert.equal(state.machine_state.cancellation_requested, true);
        assert.equal(current.state, "running", "a concurrent cancellation must prevent success finalization");
        assert.equal(bucketWrites, 1);
        assert.equal(bucketDeletes, 1, "the uncommitted run artifact must be removed after cancellation wins");
        assert.equal(providerReads, 1);
        continue;
      }
      assert.equal(firstRpc.result.isError, true, `${fault} failure must remain visible: ${JSON.stringify(firstRpc.result)}`);
      assert.equal(current.state, "running", `${fault} failure must not mark an unpersisted result successful`);

      const retryResponse = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
      const retryRpc = await retryResponse.json();
      assert.equal(retryRpc.result.isError, false);
      assert.equal(JSON.parse(retryRpc.result.content[0].text).machine_state.state, "succeeded");
      assert.equal(current.state, "succeeded");
      assert.equal(providerReads, 2, "retry must reconcile the same deterministic Modal run");
      assert.equal(bucketWrites, 2);
    } finally {
      globalThis.fetch = originalFetch;
    }
  }
});
