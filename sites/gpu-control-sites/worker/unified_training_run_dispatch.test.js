import assert from "node:assert/strict";
import test from "node:test";
import { createHash } from "node:crypto";
import { dispatchMcpTool } from "./mcp_tool_dispatch.js";

test("experiment_status routes a listed owner training run through the same run id", async () => {
  const runId = "a".repeat(32);
  const plan = { execution_kind: "owner_selected_python", run_id: runId, provider: "modal_gpu" };
  const fingerprint = createHash('sha256').update(JSON.stringify(['owner',JSON.stringify(plan)])).digest('hex');
  const planRow = { fingerprint, plan_json: JSON.stringify(plan), expires_at: Math.floor(Date.now() / 1000) + 300,
    cancelled_at: null, dispatch_claimed_at: 1, dispatch_rejection: null,
    cleanup_confirmed_at: null, provider_result_json: null, provider_observation_json: null };
  const statements = [];
  const env = { DB: { prepare(sql) { return { bind(...values) {
    statements.push({ sql, values });
    return {
      first: async () => sql.includes("training_authorizations") ? null :
        sql.includes("SELECT plan_json, fingerprint") ? { plan_json: planRow.plan_json,
          fingerprint, dispatch_claimed_at: 1 } : planRow,
      run: async () => ({ meta: { changes: 1 } }),
    };
  } }; } } };
  const result = await dispatchMcpTool("experiment_status", { run_id: runId },
    new Request("https://site.invalid/mcp"), env, {}, { owner_id: "owner" }, {
      trainingAdapterConfigured: () => true,
      trainingDelegate: async (_env, _owner, name, args) => {
        assert.equal(name, "training_status");
        assert.equal(args.run_id, runId);
        return { state: "running", cleanup_state: "unknown" };
      },
    });
  assert.equal(result.machine_state.run_id, runId);
  assert.equal(result.machine_state.state, "running");
  assert.equal(result.machine_state.cleanup_state, "unknown");
  assert.deepEqual(result.next_allowed_actions, ["training_status", "training_cancel"]);
  assert.ok(statements.some(({ sql, values }) => sql.includes("provider_observation_json") && values.includes(runId)));
});

test("experiment_result returns completed output while clearly marking GPU evidence unverified", async () => {
  const runId = "a".repeat(32), fingerprint = "b".repeat(64);
  const planRow = { fingerprint, plan_json: JSON.stringify({ execution_kind: "owner_selected_python", provider: "kaggle" }),
    expires_at: 2000000000, cancelled_at: null, dispatch_claimed_at: 1, dispatch_rejection: null,
    cleanup_confirmed_at: 12, provider_observation_json: null, cancel_requested_at: null,
    provider_result_json: JSON.stringify({ state: "completed_gpu_unverified", gpu_used: null, exit_code: 0 }) };
  const env = { DB: { prepare(sql) { return { bind() { return {
    first: async () => sql.includes("training_authorizations") ? null : planRow,
  }; } }; } } };
  const result = await dispatchMcpTool("experiment_result", { run_id: runId },
    new Request("https://site.invalid/mcp"), env, {}, { owner_id: "owner" }, {
      trainingAdapterConfigured: () => true,
      trainingDelegate: async () => assert.fail("saved terminal result should not require provider contact"),
    });
  assert.equal(result.machine_state.state, "completed_gpu_unverified");
  assert.equal(result.machine_state.gpu_used, null);
  assert.equal(result.machine_state.gpu_usage_evidence, "unverified");
  assert.match(result.human_summary, /実GPUの使用は確認できていません/);
});
