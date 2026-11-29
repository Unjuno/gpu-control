import assert from "node:assert/strict";
import test from "node:test";
import {
  imageDigest,
  sourceSha,
  modalApiUrl,
  approvedPlan,
  submitArgs,
  storedPlan,
  environment,
  worker
} from "../test-support/worker_integration_fixtures.js";
import { callMcpTool } from "../test-support/mcp_tools_call.js";

test("rejects legacy checksum parameters from the inference tool", async () => {
  const response = await callMcpTool(worker, environment(), "test-owner", "experiment_prepare", {
    repository: "Unjuno/gpu-control", commit: sourceSha, workload: "cpu-smoke-v1",
    parameters: { iterations: 1000, seed: 61112 }, runtime_seconds: 30,
    max_cost_usd: "0.01", idempotency_key: "legacy-smoke-key",
  }, { id: 9 });
  const rpc = await response.json();
  assert.equal(rpc.result.isError, true);
  assert.deepEqual(JSON.parse(rpc.result.content[0].text), { error: "INVALID_ARGUMENTS" });
});

test("rejects a zero-dollar cost ceiling for usage-billed Modal Sandbox compute", async () => {
  const env = environment();
  env.DB.prepare = () => { throw new Error("invalid cost ceiling must fail before D1"); };
  const response = await callMcpTool(worker, env, "test-owner", "experiment_prepare", {
    repository: "Unjuno/gpu-control", commit: sourceSha, workload: "tiny-stories-inference-v1",
    parameters: { prompt: "Once", max_new_tokens: 1, seed: 1 }, runtime_seconds: 30,
    max_cost_usd: "0.00", idempotency_key: "zero-cost-denied",
  });
  const rpc = await response.json();
  assert.equal(rpc.result.isError, true);
  assert.deepEqual(JSON.parse(rpc.result.content[0].text), { error: "INVALID_ARGUMENTS" });
});

test("registered workload ID resolves fixed CPU defaults without provider calls", async () => {
  const env = environment();
  const writes = [];
  let fingerprint;
  env.DB.prepare = (sql) => ({ bind(...values) { return {
    async run() { writes.push({ sql, values }); if (sql.includes("INSERT OR IGNORE INTO plans")) fingerprint = values[3]; return { meta: { changes: 1 } }; },
    async first() { return { id: "d".repeat(32), fingerprint, image_digest: imageDigest,
      state: "prepared", expires_at: Math.floor(Date.now() / 1000) + 600 }; },
  }; } });

  const response = await callMcpTool(worker, env, "test-owner", "experiment_prepare", {
    workload_id: "tiny-stories-inference-v1",
  });
  const result = JSON.parse((await response.json()).result.content[0].text);
  assert.equal(result.status, "ok");
  assert.equal(result.machine_state.provider, "modal_cpu");
  assert.deepEqual(result.machine_state.approved_plan, approvedPlan({ prompt: "Once", max_new_tokens: 1,
    seed: 61112, runtime_seconds: 30, estimated_sandbox_cost_usd: "0.0013" }));
  assert.equal(writes.length, 1);
  assert.match(writes[0].sql, /INSERT OR IGNORE INTO plans/);
});

test("registered RunPod workload ID resolves its fixed plan without allocating a job", async () => {
  const env = environment();
  Object.assign(env, {
    RUNPOD_API_KEY: "safe-runpod-key-with-enough-bytes",
    RUNPOD_WORKLOAD_IMAGE: `ghcr.io/unjuno/gpu-control-runpod-canary@sha256:${"a".repeat(64)}`,
    RUNPOD_GPU_ID: "NVIDIA RTX 2000 Ada Generation", RUNPOD_SERVERLESS_ENDPOINT_ID: "endpoint_test_123",
    RUNPOD_SERVERLESS_HOURLY_PRICE_USD: "0.580000", RUNPOD_SERVERLESS_GPU_POOL_ID: "ADA_16",
    RUNPOD_WORKLOAD_SOURCE_SHA: sourceSha, RUNPOD_WORKLOAD_ADMISSION_ENABLED: "true",
    RUNPOD_LIVE_COMPLETION_TRANSPORT_VERIFIED: "true",
  });
  let inserted = false;
  let plan;
  let fingerprint;
  let persistedPlanJson;
  env.DB.prepare = (sql) => ({ bind(...values) { return {
    async run() { if (sql.includes("INSERT OR IGNORE INTO plans")) { inserted = true; fingerprint = values[3]; persistedPlanJson = values.at(-2); plan = JSON.parse(persistedPlanJson); } return { meta: { changes: 1 } }; },
    async first() { return inserted ? { id: "f".repeat(32), fingerprint, provider_plan_json: persistedPlanJson,
      state: "prepared", expires_at: Math.floor(Date.now() / 1000) + 600 } : null; },
  }; } });
  env.fetch = async () => { throw new Error("prepare must not call RunPod"); };

  const response = await callMcpTool(worker, env, "test-owner", "experiment_prepare", { workload_id: "runpod-gpu-canary-v1" });
  const result = JSON.parse((await response.json()).result.content[0].text);
  assert.equal(result.status, "ok");
  assert.equal(result.provider_approved_plan.source_sha, sourceSha);
  assert.equal(result.provider_approved_plan.max_cost_usd, "1.00");
  assert.equal(inserted, true);
});

test("registered ZeroGPU workload resolves only an owned completed Kaggle artifact", async () => {
  const sourceRun = "1".repeat(32);
  // Artifact repository commits are created per run and are distinct from
  // the fixed Hugging Face Space source revision in the workload registry.
  const revision = "8".repeat(40);
  const artifactSha = "3".repeat(64);
  const env = environment();
  env.PROVIDER_ADAPTER_URL = "https://unjuno--gpu-control-provider-adapter-provider-adapter-api.us-east.modal.run";
  env.PROVIDER_ADAPTER_KEY_ID = "sites-v1";
  env.PROVIDER_ADAPTER_HMAC_KEY_B64 = Buffer.alloc(32, 7).toString("base64");
  env.PROVIDER_ADAPTER_PROXY_TOKEN_ID = "wk-adaptertest123";
  env.PROVIDER_ADAPTER_PROXY_TOKEN_SECRET = "ws-adaptertestsecret123";
  let persistedApprovedPlan;
  env.DB.prepare = (sql) => ({ bind(...values) { return {
    async all() {
      if (sql.includes("gateway_delegated_plans")) return { results: [{ source_run_id: sourceRun,
        approved_plan_json: JSON.stringify({ source_sha: sourceSha }),
        provider_response_json: JSON.stringify({ cleanup_confirmed: true, result: { external_artifacts: [{
          service: "huggingface_hub", private: true, repo_type: "model", repo_id: "Unjuno/gpu-control-orbitune-artifacts",
          revision, path_in_repo: `runs/${sourceRun}/orbitune-output.zip`, sha256: artifactSha,
          run_id: sourceRun, source_sha: sourceSha,
        }] } }) }] };
      return { results: [] };
    },
    async first() {
      if (sql.includes("FROM runs r JOIN plans p")) return null;
      if (sql.includes("gateway_delegated_plans") && sql.includes("WHERE owner_id=? AND id=?")) return {
        source_run_id: sourceRun, approved_plan_json: JSON.stringify({ source_sha: sourceSha }),
        provider_response_json: JSON.stringify({ cleanup_confirmed: true, result: { external_artifacts: [{
          service: "huggingface_hub", private: true, repo_type: "model", repo_id: "Unjuno/gpu-control-orbitune-artifacts",
          revision, path_in_repo: `runs/${sourceRun}/orbitune-output.zip`, sha256: artifactSha,
          run_id: sourceRun, source_sha: sourceSha,
        }] } }),
      };
      return { id: "4".repeat(32), fingerprint: "5".repeat(64), workload: "orbitune-zero-gpu-eval-v1",
        approved_plan_json: persistedApprovedPlan, state: "prepared", expires_at: Math.floor(Date.now() / 1000) + 600 };
    },
    async run() { if (sql.includes("INSERT OR IGNORE INTO gateway_delegated_plans")) persistedApprovedPlan = values[5]; return { meta: { changes: 1 } }; },
  }; } });
  let delegated;
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (_url, init) => {
    delegated = JSON.parse(init.body).arguments;
    return new Response(JSON.stringify({ schema_version: 2, status: "ok", human_summary: "prepared",
      machine_state: { run_id: "4".repeat(32), plan_fingerprint: "5".repeat(64), state: "prepared" },
      approved_plan: { schema_version: 2, workload: "orbitune-zero-gpu-eval-v1", repository: "Unjuno/orbitune",
        source_sha: "44a1b806160ab5bc721a370d034a6dfcb28f27a8", provider: "huggingface_space", max_cost_usd: "0", paid_fallback_allowed: false } }));
  };

  try {
    const response = await callMcpTool(worker, env, "test-owner", "experiment_prepare", {
      workload_id: "orbitune-zero-gpu-eval-v1", source_run_id: sourceRun,
    });
    const result = JSON.parse((await response.json()).result.content[0].text);
    assert.equal(result.status, "ok", JSON.stringify(result));
    assert.equal(result.machine_state.source_run_id, sourceRun);
    assert.equal(delegated.repository, "Unjuno/orbitune");
    assert.equal(delegated.commit, "44a1b806160ab5bc721a370d034a6dfcb28f27a8");
    assert.equal(delegated.parameters.artifact_revision, revision);
    assert.equal(delegated.parameters.artifact_sha256, artifactSha);
    assert.equal(delegated.max_cost_usd, "0");
  } finally { globalThis.fetch = originalFetch; }
});

test("Runpod prepare fails closed before provider access when completion transport is unverified", async () => {
  const env = environment();
  Object.assign(env, {
    RUNPOD_API_KEY: "safe-runpod-key-with-enough-bytes",
    RUNPOD_WORKLOAD_IMAGE: `ghcr.io/unjuno/gpu-control-runpod-canary@sha256:${"a".repeat(64)}`,
    RUNPOD_GPU_ID: "NVIDIA RTX 2000 Ada Generation",
    RUNPOD_SERVERLESS_ENDPOINT_ID: "endpoint_test_123",
    RUNPOD_SERVERLESS_HOURLY_PRICE_USD: "0.580000",
    RUNPOD_SERVERLESS_GPU_POOL_ID: "ADA_16",
    RUNPOD_WORKLOAD_SOURCE_SHA: sourceSha,
    RUNPOD_WORKLOAD_ADMISSION_ENABLED: "true",
    RUNPOD_LIVE_COMPLETION_TRANSPORT_VERIFIED: "false",
  });
  env.DB.prepare = () => { throw new Error("unverified transport must fail before D1 or provider access"); };
  const response = await callMcpTool(worker, env, "test-owner", "experiment_prepare", {
    repository: "Unjuno/gpu-control", commit: sourceSha, workload: "runpod-gpu-canary-v1",
    parameters: {}, runtime_seconds: 30, max_cost_usd: "1.00", idempotency_key: "runpod-unverified",
  });
  const result = JSON.parse((await response.json()).result.content[0].text);
  assert.equal(result.status, "blocked");
  assert.equal(result.blocking_reason, "RUNPOD_LIVE_COMPLETION_TRANSPORT_UNVERIFIED");
  assert.equal(result.machine_state.job_submitted, false);
});

test("rejects a malformed UTF-16 prompt before writing a plan", async () => {
  const response = await callMcpTool(worker, environment(), "test-owner", "experiment_prepare", {
    repository: "Unjuno/gpu-control", commit: sourceSha, workload: "tiny-stories-inference-v1",
    parameters: { prompt: "\ud800", max_new_tokens: 8, seed: 1 }, runtime_seconds: 30,
    max_cost_usd: "0.01", idempotency_key: "invalid-unicode-key",
  }, { id: 10 });
  const rpc = await response.json();
  assert.deepEqual(JSON.parse(rpc.result.content[0].text), { error: "INVALID_ARGUMENTS" });
});

test("prepare idempotency keys are isolated by Site owner", async () => {
  const plans = new Map();
  const env = environment();
  env.DB.prepare = (sql) => ({ bind(...values) {
    if (sql.includes("INSERT OR IGNORE INTO plans")) {
      assert.match(sql, /owner_id/);
      return { async run() {
        const [id, owner, key, fingerprint, , , , digest] = values;
        const mapKey = `${owner}:${key}`;
        if (!plans.has(mapKey)) plans.set(mapKey, { id, fingerprint, image_digest: digest,
          state: "prepared", expires_at: Math.floor(Date.now() / 1000) + 300 });
      } };
    }
    assert.match(sql, /WHERE owner_id = \? AND idempotency_key = \?/);
    return { async first() { return plans.get(`${values[0]}:${values[1]}`) || null; } };
  } });

  const args = { repository: "Unjuno/gpu-control", commit: sourceSha,
    workload: "tiny-stories-inference-v1",
    parameters: { prompt: "A", max_new_tokens: 1, seed: 1 },
    runtime_seconds: 10, max_cost_usd: "0.01", idempotency_key: "same-key-0001" };
  const firstResult = JSON.parse((await (await callMcpTool(worker, env, "test-owner", "experiment_prepare", args)).json()).result.content[0].text);
  env.GPU_CONTROL_ALLOWED_USER_IDS = "different-owner";
  const secondResult = JSON.parse((await (await callMcpTool(worker, env, "different-owner", "experiment_prepare", args)).json()).result.content[0].text);
  const first = firstResult.machine_state;
  const second = secondResult.machine_state;

  assert.equal(first.state, "prepared");
  assert.equal(first.approval_required, true);
  assert.equal(first.authorization_surface, "mcp_destructive_write_action");
  assert.equal(first.approved_plan.prompt, "A");
  assert.equal(first.approved_plan.max_cost_usd, "0.01");
  assert.equal(first.approved_plan.estimated_sandbox_cost_usd, "0.0005");
  assert.equal(first.approved_plan.gpu_allowed, false);
  assert.equal(first.approved_plan.control_function_cost_included, false);
  assert.equal(first.authorization_url, undefined);
  assert.equal(second.state, "prepared");
  assert.equal(first.estimated_sandbox_cost_usd, "0.0005");
  assert.equal(first.max_sandbox_cost_usd, "0.01");
  assert.deepEqual(first.sandbox_resources, {
    cpu_request_physical_cores: 1, cpu_limit_physical_cores: 1,
    memory_request_mib: 512, memory_limit_mib: 512,
  });
  assert.equal(first.control_function_cost_included, false);
  assert.equal(first.cost_is_estimate, true);
  assert.equal(first.credit_eligible, true);
  assert.notEqual(first.run_id, second.run_id);
  assert.equal(plans.size, 2);
});



test("keeps Modal submission blocked until the provider is configured", async () => {
  const env = environment();
  const plan = storedPlan("f".repeat(32), "a".repeat(64));
  env.DB.prepare = (sql) => ({ bind() { return { first: async () => {
    if (sql.startsWith("SELECT id, state, created_at FROM runs WHERE owner_id=?")) return null;
    if (sql.includes("FROM plans WHERE id=?")) return plan;
    if (sql.includes("FROM human_authorizations")) return { id: "a".repeat(32), fingerprint: "a".repeat(64), expires_at: Math.floor(Date.now() / 1000) + 300, consumed_at: null };
    return null;
  } }; } });
  let writes = 0;
  env.DB.batch = async () => { writes++; throw new Error("blocked submission must not write"); };
  const response = await callMcpTool(worker, env, "test-owner", "experiment_submit", {
    ...submitArgs("f".repeat(32), "a".repeat(64)),
  });
  const rpc = await response.json();
  assert.equal(rpc.result.isError, false);
  const result = JSON.parse(rpc.result.content[0].text);
  assert.equal(result.status, "blocked");
  assert.equal(result.blocking_reason, "MODAL_PROVIDER_NOT_CONFIGURED");
  assert.equal(writes, 0);
});

test("confirmed ChatGPT submit records an exact one-use authorization without a browser session", async () => {
  const runId = "8".repeat(32);
  const fingerprint = "9".repeat(64);
  const plan = storedPlan(runId, fingerprint);
  const env = environment();
  let authorization = null;
  let authorizationInsert = null;
  let batches = 0;
  env.DB.prepare = (sql) => ({ bind(...values) { return {
    async first() {
      if (sql.startsWith("SELECT id, state, created_at FROM runs WHERE owner_id=?")) return null;
      if (sql.includes("FROM plans WHERE id=?")) return plan;
      if (sql.includes("FROM human_authorizations")) return authorization;
      throw new Error(`unexpected ChatGPT authorization query: ${sql}`);
    },
    async run() {
      assert.match(sql, /chatgpt_mcp_write_confirmation/);
      assert.match(sql, /json_extract\(p\.parameters_json/);
      authorizationInsert = { source: "chatgpt_mcp_write_confirmation", owner_id: values[5], plan_id: values[4],
        fingerprint: values[6], authorized_at: values[2], expires_at: Math.min(values[3], plan.expires_at), consumed_at: null };
      authorization = { id: values[0], fingerprint: values[6], expires_at: authorizationInsert.expires_at, consumed_at: null };
      return { meta: { changes: 1 } };
    },
  }; } });
  env.DB.batch = async () => { batches++; throw new Error("provider-disabled submit must not reserve a run"); };

  const response = await callMcpTool(worker, env, "test-owner", "experiment_submit", submitArgs(runId, fingerprint));
  const rpc = await response.json();
  const result = JSON.parse(rpc.result.content[0].text);
  assert.equal(rpc.result.isError, false);
  assert.equal(result.blocking_reason, "MODAL_PROVIDER_NOT_CONFIGURED");
  assert.equal(authorizationInsert.owner_id, "test-owner");
  assert.equal(authorizationInsert.plan_id, runId);
  assert.equal(authorizationInsert.fingerprint, fingerprint);
  assert.equal(authorizationInsert.source, "chatgpt_mcp_write_confirmation");
  assert.ok(authorizationInsert.expires_at <= plan.expires_at);
  assert.equal(authorization.consumed_at, null);
  assert.equal(batches, 0);
});

test("ChatGPT submit rejects plan review values that do not match the exact owner-bound plan", async () => {
  const env = environment({ admission: "true" });
  const plan = storedPlan("c".repeat(32), "e".repeat(64));
  let providerRequests = 0;
  let dbWrites = 0;
  let authorization = null;
  env.MODAL_API_URL = modalApiUrl;
  env.MODAL_PROXY_TOKEN_ID = `wk-${"t".repeat(16)}`;
  env.MODAL_PROXY_TOKEN_SECRET = `ws-${"s".repeat(16)}`;
  env.MODAL_WORKLOAD_IMAGE_FINGERPRINT = "f".repeat(64);
  env.DB.prepare = (sql) => ({ bind() { return { first: async () => {
    if (sql.startsWith("SELECT id, state, created_at FROM runs WHERE owner_id=?")) return null;
    if (sql.includes("FROM plans WHERE id=?")) return plan;
    if (sql.includes("FROM human_authorizations")) return authorization;
    return null;
  }, async run() { dbWrites++; return { success: true }; } }; } });
  env.DB.batch = async () => { dbWrites++; throw new Error("unconfirmed plan reached D1 batch"); };
  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => { providerRequests++; throw new Error("unconfirmed plan reached Modal"); };
    const response = await callMcpTool(worker, env, "test-owner", "experiment_submit",
      submitArgs("c".repeat(32), "e".repeat(64), approvedPlan({ prompt: "changed" })));
    const rpc = await response.json();
    const result = JSON.parse(rpc.result.content[0].text);
    assert.equal(rpc.result.isError, false);
    assert.equal(result.blocking_reason, "APPROVED_PLAN_MISMATCH_OR_EXPIRED");
    assert.equal(result.machine_state.authorization_required, true);
    assert.equal(providerRequests, 0);
    assert.equal(dbWrites, 0);

    plan.expires_at = Math.floor(Date.now() / 1000) - 1;
    const expiredResponse = await callMcpTool(worker, env, "test-owner", "experiment_submit",
      submitArgs("c".repeat(32), "e".repeat(64)));
    const expiredRpc = await expiredResponse.json();
    const expired = JSON.parse(expiredRpc.result.content[0].text);
    assert.equal(expired.blocking_reason, "APPROVED_PLAN_MISMATCH_OR_EXPIRED");
    assert.equal(expired.authorization_url, undefined);
    assert.equal(providerRequests, 0);
    assert.equal(dbWrites, 0);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("retired Runner routes stay closed even when a legacy bearer is supplied", async () => {
  const env = environment();
  env.RUNNER_BEARER_TOKEN = "x".repeat(48);
  env.DB.prepare = () => { throw new Error("retired route reached D1"); };
  for (const path of ["/runner/heartbeat", "/runner/claim", "/runner/result"]) {
    const response = await worker.fetch(new Request(`https://site.invalid${path}`, {
      method: "POST", headers: { authorization: `Bearer ${env.RUNNER_BEARER_TOKEN}` }, body: "{}",
    }), env);
    assert.equal(response.status, 404, path);
    assert.deepEqual(await response.json(), { error: "NOT_FOUND" });
  }
});
