import assert from "node:assert/strict";
import test from "node:test";
import { environment, worker } from "../test-support/worker_integration_fixtures.js";
import { callMcpTool } from "../test-support/mcp_tools_call.js";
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
