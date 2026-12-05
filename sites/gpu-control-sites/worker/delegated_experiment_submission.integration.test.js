import assert from "node:assert/strict";
import test from "node:test";
import { createHash } from "node:crypto";
import { environment, worker } from "../test-support/worker_integration_fixtures.js";
import { callMcpTool } from "../test-support/mcp_tools_call.js";
import { canonicalJson } from "./canonical_json.js";
import { providerAdapterTestPlan } from "./provider_adapter_plan.fixture.test.js";
import { WORKLOADS } from "./workload_registry.js";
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
