import test from "node:test";
import assert from "node:assert/strict";
import { GOOGLE_COLAB_WORKLOAD, readRetiredColabRun, retiredColabSnapshot } from "./retired_colab_history.js";
import { maybeDelegateRunTool } from "./delegated_experiment_lifecycle.js";

const id = "a".repeat(32);
const saved = { schema_version: 2, machine_state: { run_id: id,
  provider: "google_colab", workload: GOOGLE_COLAB_WORKLOAD, state: "succeeded",
  cleanup_state: "confirmed", metrics: { steps: 9 }, provider_handle: { private: "opaque" } } };
const plan = { id, workload: GOOGLE_COLAB_WORKLOAD, state: "submitted", submit_attempted_at: 1,
  provider_state: "succeeded", approved_plan_json: "{}", provider_response_json: JSON.stringify(saved) };

test("retired runs read a bounded, owner-bound snapshot without contacting the provider or mutating the ledger", async () => {
  const env = { DB: { prepare(sql) {
    assert.match(sql, /^SELECT /);
    return { bind(...args) { return { first: async () =>
      sql.includes("gateway_delegated_plans") && args[0] === "owner" && args[1] === id ? plan : null }; } };
  } } };
  const read = (name, owner = "owner") => maybeDelegateRunTool(env, owner, name, { run_id: id });
  assert.equal(await read("experiment_status", "other"), null);
  assert.equal((await read("experiment_cancel")).blocking_reason, "PROVIDER_RETIRED");
  assert.equal((await read("experiment_status")).machine_state.result_available, true);
  const result = await read("experiment_result");
  assert.equal(result.machine_state.result.metrics.steps, 9);
  assert.ok(!JSON.stringify(result).includes("opaque"));
});

test("mismatched, unfinished and unconfirmed saved records cannot produce a confirmed result", () => {
  for (const fields of [{ run_id: "b".repeat(32) }, { state: "running" }, { state: "failed" },
                        { cleanup_state: "unknown" }, { provider: "other" }]) {
    const value = { ...saved, machine_state: { ...saved.machine_state, ...fields } };
    const row = { ...plan, provider_response_json: JSON.stringify(value) };
    assert.equal(retiredColabSnapshot(id, "succeeded", value, 1).result_available, false);
    assert.equal(readRetiredColabRun(row, "experiment_status").machine_state.result_available, false);
    assert.equal(readRetiredColabRun(row, "experiment_result").status, "blocked");
  }
  const lost = { ...plan, provider_response_json: "{", provider_state: null };
  const status = readRetiredColabRun(lost, "experiment_status");
  assert.equal(status.machine_state.state, "uncertain");
  assert.equal(status.machine_state.cleanup_state, "unknown");
  assert.deepEqual(status.next_allowed_actions, []);
});

test("a prepared historical run cannot be resumed and a saved expiry does not assert cleanup", () => {
  const row = { ...plan, state: "prepared", expires_at: 30, submit_attempted_at: null };
  const active = readRetiredColabRun(row, "experiment_status", 10);
  assert.deepEqual(active.next_allowed_actions, []);
  assert.equal(readRetiredColabRun(row, "experiment_submit", 10).blocking_reason, "PROVIDER_RETIRED");
  const expired = readRetiredColabRun(row, "experiment_status", 31);
  assert.equal(expired.machine_state.state, "expired");
  assert.equal(expired.machine_state.cleanup_state, "not_required");
});

