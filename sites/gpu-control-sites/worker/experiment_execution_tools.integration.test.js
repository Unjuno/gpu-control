import assert from "node:assert/strict";
import test from "node:test";
import {
  modalApiUrl,
  approvedPlan,
  submitArgs,
  storedPlan,
  environment,
  worker
} from "../test-support/worker_integration_fixtures.js";
import { callMcpTool } from "../test-support/mcp_tools_call.js";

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
