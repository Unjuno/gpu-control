import assert from "node:assert/strict";
import test from "node:test";
import {
  modalApiUrl,
  submitArgs,
  storedPlan,
  environment,
  capabilities,
  worker
} from "../test-support/worker_integration_fixtures.js";
import { callMcpTool } from "../test-support/mcp_tools_call.js";
import { readModalGpuProviderEvidence } from "./modal_gpu_policy.js";
import { createHash } from "node:crypto";
import { canonicalJson } from "./canonical_json.js";
import { reserveModalGpuLease } from "./modal_gpu_active_lease.js";

test("Modal GPU account evidence is exact, short-lived, and leaves one cent of headroom", async () => {
  const body = { schema_version: 1, workspace: "unjuno", environment: "main",
    usage_limit_usd: "30.00", credits_used_usd: "0.15", charges_usd: "0.00",
    gpu: "T4", hourly_price_usd: "0.000164", price_source: "https://modal.com/pricing",
    verified_at: 900, expires_at: 1200 };
  const evidence = { ...body, evidence_id: createHash("sha256").update(canonicalJson(body)).digest("hex") };
  assert.deepEqual(await readModalGpuProviderEvidence({ MODAL_GPU_ACCOUNT_EVIDENCE_JSON: JSON.stringify(evidence) }, 1000), evidence);
  assert.equal(await readModalGpuProviderEvidence({ MODAL_GPU_ACCOUNT_EVIDENCE_JSON: JSON.stringify(evidence) }, 1201), null);
  const projectUsageAboveInternalLimit = { ...body, credits_used_usd: "1.00" };
  projectUsageAboveInternalLimit.evidence_id = createHash("sha256")
    .update(canonicalJson(projectUsageAboveInternalLimit)).digest("hex");
  assert.deepEqual(await readModalGpuProviderEvidence({ MODAL_GPU_ACCOUNT_EVIDENCE_JSON:
    JSON.stringify(projectUsageAboveInternalLimit) }, 1000), projectUsageAboveInternalLimit);
  const exhausted = { ...body, credits_used_usd: "30.00" };
  exhausted.evidence_id = createHash("sha256").update(canonicalJson(exhausted)).digest("hex");
  assert.equal(await readModalGpuProviderEvidence({ MODAL_GPU_ACCOUNT_EVIDENCE_JSON: JSON.stringify(exhausted) }, 1000), null);
  assert.equal(await readModalGpuProviderEvidence({ MODAL_GPU_ACCOUNT_EVIDENCE_JSON: JSON.stringify({ ...evidence,
    hourly_price_usd: "0.000165" }) }, 1000), null);
});

test("Modal GPU active lease serializes distinct plans and permits exact retry", async () => {
  let lease = null;
  const env = { DB: { prepare(sql) { return {
    bind(...values) { return { async run() {
      if (sql.includes("INSERT OR IGNORE INTO modal_gpu_active_lease")) {
        if (lease) return { meta: { changes: 0 } };
        lease = { run_id: values[0], plan_fingerprint: values[1], state: "submitting" };
        return { meta: { changes: 1 } };
      }
      throw new Error("unexpected lease write");
    } }; },
    async first() { return lease; },
  }; } } };
  assert.equal(await reserveModalGpuLease(env, { runId: "a".repeat(32), fingerprint: "b".repeat(64), now: 1000 }), true);
  assert.equal(await reserveModalGpuLease(env, { runId: "a".repeat(32), fingerprint: "b".repeat(64), now: 1001 }), true);
  assert.equal(await reserveModalGpuLease(env, { runId: "c".repeat(32), fingerprint: "d".repeat(64), now: 1002 }), false);
});

test("authorized submission still bounds and cancels oversized Modal health responses", async () => {
  const env = environment({ admission: "true" });
  env.MODAL_PROVIDER_ADMISSION_ENABLED = "true";
  env.MODAL_API_URL = modalApiUrl;
  env.MODAL_PROXY_TOKEN_ID = `wk-${"t".repeat(16)}`;
  env.MODAL_PROXY_TOKEN_SECRET = `ws-${"s".repeat(16)}`;
  env.MODAL_WORKLOAD_IMAGE_FINGERPRINT = "f".repeat(64);
  env.BUCKET = { put: async () => {} };
  const fingerprint = "e".repeat(64);
  const runId = "c".repeat(32);
  const plan = storedPlan(runId, fingerprint);
  let healthBudgetUsed = false;
  let planHealthUsed = false;
  env.DB.prepare = (sql) => ({ bind() { return {
    first: async () => {
    if (sql.startsWith("SELECT id, state, created_at FROM runs WHERE owner_id=?")) return null;
    if (sql.includes("FROM plans WHERE id=?")) return plan;
    if (sql.includes("FROM human_authorizations")) return { id: "a".repeat(32), fingerprint,
      expires_at: Math.floor(Date.now() / 1000) + 300, consumed_at: null };
    return null;
    },
    async run() {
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
      return { meta: { changes: 1 } };
    },
  }; } });
  let batchCalls = 0;
  env.DB.batch = async () => { batchCalls++; throw new Error("unhealthy provider must not reserve a run"); };
  const originalFetch = globalThis.fetch;
  let cancelCalls = 0;
  let healthCalls = 0;
  try {
    globalThis.fetch = async () => { healthCalls++; return new Response(new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode("x".repeat(4096)));
        controller.enqueue(new TextEncoder().encode("y".repeat(4097)));
      },
      cancel() { cancelCalls++; },
    })); };
    const response = await callMcpTool(worker, env, "test-owner", "experiment_submit", submitArgs(runId, fingerprint));
    const rpc = await response.json();
    const result = JSON.parse(rpc.result.content[0].text);
    assert.equal(rpc.result.isError, false);
    assert.equal(result.status, "blocked");
    assert.equal(cancelCalls, 1);
    assert.equal(healthCalls, 1);
    assert.equal(batchCalls, 0);
    const retryResponse = await callMcpTool(worker, env, "test-owner", "experiment_submit", submitArgs(runId, fingerprint));
    const retry = JSON.parse((await retryResponse.json()).result.content[0].text);
    assert.equal(retry.blocking_reason, "MODAL_HEALTH_CHECK_RATE_LIMITED");
    assert.equal(healthCalls, 1, "a failed health response cannot be retried within the workspace budget");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("parallel submits for one confirmed plan reserve at most one billable health call", async () => {
  const env = environment({ admission: "true" });
  env.MODAL_API_URL = modalApiUrl;
  env.MODAL_PROXY_TOKEN_ID = `wk-${"t".repeat(16)}`;
  env.MODAL_PROXY_TOKEN_SECRET = `ws-${"s".repeat(16)}`;
  env.MODAL_WORKLOAD_IMAGE_FINGERPRINT = "f".repeat(64);
  env.BUCKET = { put: async () => {} };
  const fingerprint = "e".repeat(64);
  const runId = "c".repeat(32);
  const plan = storedPlan(runId, fingerprint);
  let workspaceReserved = false;
  let planReserved = false;
  let providerBudgetReserved = false;
  let batchCalls = 0;
  let healthCalls = 0;
  env.DB.prepare = (sql) => ({ bind() { return {
    async first() {
      if (sql.startsWith("SELECT id, state, created_at FROM runs WHERE owner_id=?")) return null;
      if (sql.includes("SELECT ready FROM modal_authorized_health_checks")) return null;
      if (sql.includes("FROM plans WHERE id=?")) return plan;
      if (sql.includes("FROM human_authorizations")) return { id: "a".repeat(32), fingerprint,
        expires_at: Math.floor(Date.now() / 1000) + 300, consumed_at: null };
      if (sql.includes("FROM provider_budget_reservations WHERE run_id=?")) return providerBudgetReserved
        ? { provider: "modal_cpu", period_key: new Date().toISOString().slice(0, 7), reserved_microusd: 10000 }
        : null;
      return null;
    },
    async run() {
      if (sql.includes("modal_health_check_limits")) {
        if (workspaceReserved) return { meta: { changes: 0 } };
        workspaceReserved = true;
        return { meta: { changes: 1 } };
      }
      if (sql.includes("INSERT INTO modal_authorized_health_checks")) {
        if (planReserved) return { meta: { changes: 0 } };
        planReserved = true;
        return { meta: { changes: 1 } };
      }
      if (sql.includes("UPDATE modal_authorized_health_checks")) return { meta: { changes: 1 } };
      if (sql.includes("INSERT INTO provider_budget_reservations")) {
        if (providerBudgetReserved) return { meta: { changes: 0 } };
        providerBudgetReserved = true;
        return { meta: { changes: 1 } };
      }
      throw new Error(`unexpected D1 write query: ${sql}`);
    },
  }; } });
  env.DB.batch = async () => { batchCalls++; throw new Error("failed health must not reserve a run"); };

  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => {
      healthCalls++;
      return new Response("unavailable", { status: 503 });
    };
    const responses = await Promise.all([
      callMcpTool(worker, env, "test-owner", "experiment_submit", submitArgs(runId, fingerprint)),
      callMcpTool(worker, env, "test-owner", "experiment_submit", submitArgs(runId, fingerprint)),
    ]);
    const outcomes = await Promise.all(responses.map(async (response) => {
      const rpc = await response.json();
      return JSON.parse(rpc.result.content[0].text);
    }));
    assert.equal(healthCalls, 1, "the shared workspace reservation allows only one provider health call");
    assert.equal(batchCalls, 0, "failed health checks must not consume authorization or reserve a run");
    assert.deepEqual(outcomes.map((outcome) => outcome.blocking_reason).sort(), [
      "MODAL_HEALTH_CHECK_RATE_LIMITED",
      "MODAL_PROVIDER_HEALTH_FAILED",
    ]);
    const failed = outcomes.find((outcome) => outcome.blocking_reason === "MODAL_PROVIDER_HEALTH_FAILED");
    assert.deepEqual(failed.machine_state.provider_health_checks, {
      configured: true,
      request_succeeded: false,
      error_code: "MODAL_PROVIDER_HTTP_5XX",
    });
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("capabilities reports configured Modal without a health probe while admission remains disabled", async () => {
  const env = environment();
  env.MODAL_API_URL = modalApiUrl;
  env.MODAL_PROXY_TOKEN_ID = "wk-" + "t".repeat(16);
  env.MODAL_PROXY_TOKEN_SECRET = "ws-" + "s".repeat(16);
  env.MODAL_WORKLOAD_IMAGE_FINGERPRINT = "f".repeat(64);
  env.BUCKET = { put: async () => {} };
  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => { throw new Error("capabilities must defer provider health"); };
    const result = await capabilities(env);
    assert.equal(result.machine_state.provider_ready, null);
    assert.equal(result.machine_state.provider_configured, true);
    assert.deepEqual(result.machine_state.provider_health_checks, { configured: true, deferred_until_authorized_submit: true });
    assert.equal(result.machine_state.admission_enabled, false);
    assert.equal(result.machine_state.available, false);
    assert.equal(result.machine_state.free, false);
    assert.equal(result.machine_state.paid, true);
    assert.equal(result.machine_state.credit_eligible, true);
    assert.equal(result.machine_state.estimated_max_sandbox_cost_usd, "0.0013");
    assert.deepEqual(result.machine_state.sandbox_resources, {
      cpu_request_physical_cores: 1, cpu_limit_physical_cores: 1,
      memory_request_mib: 512, memory_limit_mib: 512,
    });
    assert.equal(result.providers[0].paid, true);
    assert.equal(result.providers[0].credit_eligible, true);
    assert.equal(result.provider_budgets[0].monthly_limit_usd, "30.00");
    assert.equal(result.provider_budgets[0].per_run_limit_usd, "1.00");
    assert.equal(result.blocking_reason, "CPU_WORKLOAD_ADMISSION_DISABLED");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("capabilities avoids Modal cold starts", async () => {
  const env = environment();
  env.MODAL_API_URL = modalApiUrl;
  env.MODAL_PROXY_TOKEN_ID = `wk-${"t".repeat(16)}`;
  env.MODAL_PROXY_TOKEN_SECRET = `ws-${"s".repeat(16)}`;
  env.MODAL_WORKLOAD_IMAGE_FINGERPRINT = "f".repeat(64);
  env.BUCKET = { put: async () => {} };

  const originalFetch = globalThis.fetch;
  try {
    let providerCalls = 0;
    globalThis.fetch = async () => { providerCalls++; throw new Error("capabilities must not contact Modal"); };
    const result = await capabilities(env);
    assert.equal(result.machine_state.provider_ready, null);
    assert.equal(providerCalls, 0);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
