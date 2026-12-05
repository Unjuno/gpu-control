import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { createMigratedSitesDatabase } from "../test-support/migrated_sites_database.js";

import { readDelegatedPlan, persistProviderAdapterRunResponse, publicProviderAdapterResponse } from "./provider_adapter_run_store.js";
import { WORKLOADS } from "./workload_registry.js";
import { PUBLIC_CLEANUP_STATES, PUBLIC_NONTERMINAL_STATES, PUBLIC_RUN_STATES, PUBLIC_TERMINAL_STATES,
  PROVIDER_CLEANUP_ORDER, PROVIDER_STATE_ORDER, PROVIDER_ADAPTER_RUN_STATES,
  PROVIDER_NONTERMINAL_STATES, PROVIDER_TERMINAL_STATES,
  TRAINING_CLEANUP_ORDER, TRAINING_CLEANUP_STATES, TRAINING_OBSERVATION_ORDER, TRAINING_OBSERVATION_STATES,
  TRAINING_CANCELLABLE_STATES, TRAINING_RECONCILIATION_ORDER, TRAINING_RECONCILIATION_STATES,
  TRAINING_TERMINAL_STATES } from "./provider_lifecycle_contract.js";

const stateContract = JSON.parse(readFileSync(new URL("../contracts/provider-lifecycle-states.json", import.meta.url), "utf8"));
const observationCases = JSON.parse(readFileSync(new URL("../contracts/provider-observation-cases.json", import.meta.url), "utf8"));

function database(runId = "1".repeat(32)) {
  const { sqlite, DB, close } = createMigratedSitesDatabase();
  const insert = sqlite.prepare(`INSERT INTO gateway_delegated_plans
    (id, owner_id, idempotency_key, fingerprint, workload, approved_plan_json, state, created_at, expires_at)
    VALUES (?, ?, ?, ?, ?, ?, 'submitted', 1, 9999999999)`);
  insert.run(runId, "owner-a", "test-idempotency-key", "a".repeat(64),
    WORKLOADS.kaggle_training.id, "{}");
  return { db: DB, sqlite, close };
}

function providerObservationFromCase(example, runId) {
  const machine = { run_id: runId, state: example.state };
  if (Object.hasOwn(example, "result")) {
    machine.result = example.result;
    return machine;
  }
  const result = {};
  if (example.cleanup_state !== null) result.cleanup_state = example.cleanup_state;
  if (example.result_run_id !== null) result.run_id = example.result_run_id;
  if (Object.keys(result).length > 0) machine.result = result;
  return machine;
}

test("delegated plan lookup stays owner-scoped and returns only supported workloads", async () => {
  const { db, close } = database();
  try {
    assert.equal((await readDelegatedPlan({ DB: db }, "owner-a", "1".repeat(32))).id, "1".repeat(32));
    assert.equal(await readDelegatedPlan({ DB: db }, "owner-b", "1".repeat(32)), null);
    assert.equal(await readDelegatedPlan({ DB: db }, "owner-a", "2".repeat(32)), null);
  } finally { close(); }
});

test("provider observations are bounded, persisted owner-scoped, and handles are redacted publicly", async () => {
  const { db, close } = database();
  try {
    const response = { status: "pending", machine_state: { run_id: "1".repeat(32), state: "running",
      provider_handle: { provider: "kaggle", run_id: "1".repeat(32), job_id: "job-123" }, result: { step: 3 } } };
    const persisted = await persistProviderAdapterRunResponse({ DB: db }, "owner-a", "1".repeat(32), response);
    assert.deepEqual(persisted, response);
    const stored = await readDelegatedPlan({ DB: db }, "owner-a", "1".repeat(32));
    assert.equal(stored.provider_state, "running");
    assert.deepEqual(JSON.parse(stored.provider_handle_json), response.machine_state.provider_handle);
    assert.deepEqual(JSON.parse(stored.provider_response_json), response);
    const publicResponse = publicProviderAdapterResponse(response);
    assert.equal(publicResponse.machine_state.provider_handle, undefined);
    assert.equal(response.machine_state.provider_handle.job_id, "job-123");
  } finally { close(); }
});

test("submission claims are exposed and persisted as queued while the worker starts", async () => {
  const { db, close } = database();
  try {
    const response = { status: "pending", machine_state: {
      run_id: "1".repeat(32), state: "claimed",
      provider_handle: { provider: "modal", run_id: "1".repeat(32) },
    } };
    await persistProviderAdapterRunResponse({ DB: db }, "owner-a", "1".repeat(32), response);
    const stored = await readDelegatedPlan({ DB: db }, "owner-a", "1".repeat(32));
    assert.equal(stored.provider_state, "queued");
    assert.equal(JSON.parse(stored.provider_response_json).machine_state.state, "queued");
    assert.equal(response.machine_state.state, "claimed", "normalization must not mutate adapter data");
    const publicResponse = publicProviderAdapterResponse(response);
    assert.equal(publicResponse.machine_state.state, "queued");
    assert.equal(publicResponse.machine_state.provider_handle, undefined);
  } finally { close(); }
});

test("malformed handles and oversized observations are rejected before persistence", async () => {
  const { db, close } = database();
  try {
    await assert.rejects(persistProviderAdapterRunResponse({ DB: db }, "owner-a", "1".repeat(32),
      { machine_state: { provider_handle: [] } }), { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" });
    await assert.rejects(persistProviderAdapterRunResponse({ DB: db }, "owner-a", "1".repeat(32),
      { machine_state: { result: "invalid" } }), { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" });
    await assert.rejects(persistProviderAdapterRunResponse({ DB: db }, "owner-a", "1".repeat(32),
      { machine_state: { result: { payload: "x".repeat(64 * 1024) } } }),
    { message: "GATEWAY_DELEGATION_RESPONSE_TOO_LARGE" });
    const stored = await readDelegatedPlan({ DB: db }, "owner-a", "1".repeat(32));
    assert.equal(stored.provider_state, null);
    assert.equal(stored.provider_response_json, null);
  } finally { close(); }
});

test("provider observation identity and lifecycle states are bound before persistence", async () => {
  const { db, close } = database();
  try {
    assert.deepEqual(PUBLIC_RUN_STATES, stateContract.public_run_states);
    assert.deepEqual(PUBLIC_TERMINAL_STATES, stateContract.public_terminal_states);
    assert.deepEqual(PUBLIC_NONTERMINAL_STATES, stateContract.public_nonterminal_states);
    assert.deepEqual(PUBLIC_RUN_STATES.filter((state) => !PUBLIC_TERMINAL_STATES.includes(state)),
      PUBLIC_NONTERMINAL_STATES);
    assert.equal(new Set([...PUBLIC_TERMINAL_STATES, ...PUBLIC_NONTERMINAL_STATES]).size, PUBLIC_RUN_STATES.length);
    assert.ok(PUBLIC_TERMINAL_STATES.includes("expired"));
    assert.deepEqual(PUBLIC_CLEANUP_STATES, stateContract.public_cleanup_states);
    assert.deepEqual(PROVIDER_TERMINAL_STATES, stateContract.provider_terminal_states);
    assert.deepEqual(PROVIDER_NONTERMINAL_STATES, stateContract.provider_nonterminal_states);
    assert.deepEqual(PROVIDER_STATE_ORDER, stateContract.provider_state_order);
    assert.deepEqual(PROVIDER_CLEANUP_ORDER, stateContract.provider_cleanup_order);
    assert.deepEqual(TRAINING_TERMINAL_STATES, stateContract.training_terminal_states);
    assert.deepEqual(TRAINING_OBSERVATION_STATES, stateContract.training_observation_states);
    assert.deepEqual(TRAINING_CLEANUP_STATES, stateContract.training_cleanup_states);
    assert.deepEqual(TRAINING_OBSERVATION_ORDER, stateContract.training_observation_order);
    assert.deepEqual(TRAINING_CLEANUP_ORDER, stateContract.training_cleanup_order);
    assert.deepEqual(TRAINING_RECONCILIATION_STATES, stateContract.training_reconciliation_states);
    assert.deepEqual(TRAINING_RECONCILIATION_ORDER, stateContract.training_reconciliation_order);
    assert.deepEqual(TRAINING_CANCELLABLE_STATES, stateContract.training_cancellable_states);
    assert.ok(TRAINING_CANCELLABLE_STATES.every((state) => TRAINING_OBSERVATION_STATES.includes(state)));
    assert.equal(TRAINING_RECONCILIATION_STATES.includes("uncertain"), false,
      "uncertain is not comparable as lifecycle progress");
    assert.ok(TRAINING_RECONCILIATION_STATES.every((state, index, states) => index === 0 ||
      TRAINING_RECONCILIATION_ORDER[states[index - 1]] <= TRAINING_RECONCILIATION_ORDER[state]));
    assert.deepEqual(TRAINING_TERMINAL_STATES.map((state) => TRAINING_RECONCILIATION_ORDER[state]),
      Array(TRAINING_TERMINAL_STATES.length).fill(TRAINING_RECONCILIATION_ORDER[TRAINING_RECONCILIATION_STATES.at(-1)]));
    for (const state of PROVIDER_ADAPTER_RUN_STATES) {
      const isolated = database();
      await persistProviderAdapterRunResponse({ DB: isolated.db }, "owner-a", "1".repeat(32),
        { machine_state: { run_id: "1".repeat(32), state } });
      const stored = await readDelegatedPlan({ DB: isolated.db }, "owner-a", "1".repeat(32));
      assert.equal(stored.provider_state, state, state);
      isolated.close();
    }
    for (const state of PUBLIC_RUN_STATES.filter((candidate) => !PROVIDER_ADAPTER_RUN_STATES.includes(candidate))) {
      const isolated = database();
      await assert.rejects(persistProviderAdapterRunResponse({ DB: isolated.db }, "owner-a", "1".repeat(32),
        { machine_state: { run_id: "1".repeat(32), state } }),
      { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" }, state);
      isolated.close();
    }
    for (const cleanupState of PUBLIC_CLEANUP_STATES) {
      const isolated = database();
      await persistProviderAdapterRunResponse({ DB: isolated.db }, "owner-a", "1".repeat(32),
        { machine_state: { run_id: "1".repeat(32), state: "running", cleanup_state: cleanupState } });
      isolated.close();
    }
    await assert.rejects(persistProviderAdapterRunResponse({ DB: db }, "owner-a", "1".repeat(32),
      { machine_state: { run_id: "2".repeat(32), state: "running" } }),
    { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" });
    await assert.rejects(persistProviderAdapterRunResponse({ DB: db }, "owner-a", "1".repeat(32),
      { machine_state: { run_id: "1".repeat(32), state: "running", cleanup_state: "provider_gone" } }),
    { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" });
    await assert.rejects(persistProviderAdapterRunResponse({ DB: db }, "owner-a", "1".repeat(32),
      { machine_state: { run_id: "1".repeat(32), state: "running", result: {
        run_id: "2".repeat(32), cleanup_state: "confirmed" } } }),
    { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" });
    await assert.rejects(persistProviderAdapterRunResponse({ DB: db }, "owner-a", "1".repeat(32),
      { machine_state: { run_id: "1".repeat(32), state: "running", result: {
        run_id: "1".repeat(32), cleanup_state: "provider_gone" } } }),
    { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" });
    await assert.rejects(persistProviderAdapterRunResponse({ DB: db }, "owner-a", "1".repeat(32),
      { machine_state: { run_id: "1".repeat(32), state: "provider_created" } }),
    { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" });
  } finally { close(); }
});

test("conflicting cleanup claims in one provider response are rejected before persistence", async () => {
  const responses = [
    { machine_state: { run_id: "1".repeat(32), state: "succeeded", cleanup_state: "confirmed",
      result: { cleanup_state: "pending" } } },
    { machine_state: { run_id: "1".repeat(32), state: "succeeded",
      result: { cleanup_state: "confirmed" } }, result: { cleanup_state: "pending" } },
    { machine_state: { run_id: "1".repeat(32), state: "succeeded",
      cleanup_state: "confirmed", result: { cleanup_state: "confirmed" } },
      result: { cleanup_state: "unknown" } },
  ];

  for (const response of responses) {
    const { db, close } = database();
    try {
      await assert.rejects(
        persistProviderAdapterRunResponse({ DB: db }, "owner-a", "1".repeat(32), response),
        { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" },
      );
      const stored = await readDelegatedPlan({ DB: db }, "owner-a", "1".repeat(32));
      assert.equal(stored.provider_state, null);
      assert.equal(stored.provider_response_json, null);
    } finally { close(); }
  }
});

test("stale and conflicting delegated observations cannot regress terminal state or cleanup", async () => {
  const { db, close } = database();
  const owner = "owner-a";
  const runId = "1".repeat(32);
  const save = (state, cleanupState, extra = {}) => persistProviderAdapterRunResponse({ DB: db }, owner, runId,
    { status: "pending", machine_state: { run_id: runId, state,
      ...(cleanupState ? { cleanup_state: cleanupState } : {}), ...extra } });
  try {
    await save("running", "pending");
    const staleQueue = await save("queued", "unknown");
    assert.equal(staleQueue.machine_state.state, "running");
    assert.equal(staleQueue.machine_state.cleanup_state, "pending");

    await save("succeeded", "unknown", { result: { cleanup_state: "unknown", loss: 0.2 } });
    const advancedWithWeakerCleanup = await save("succeeded", "unknown");
    assert.equal(advancedWithWeakerCleanup.machine_state.cleanup_state, "pending",
      "a later execution state cannot weaken persisted cleanup evidence");
    const staleRunning = await save("running", "unknown");
    assert.equal(staleRunning.machine_state.state, "succeeded");
    assert.equal(staleRunning.machine_state.cleanup_state, "pending");
    const cleaned = await save("succeeded", "confirmed", { result: { cleanup_state: "confirmed", loss: 0.99,
      checkpoint_sha256: "d".repeat(64) } });
    assert.equal(cleaned.machine_state.state, "succeeded");
    assert.equal(cleaned.machine_state.cleanup_state, "confirmed");
    assert.equal(cleaned.machine_state.result.loss, 0.2);
    assert.equal(cleaned.machine_state.result.cleanup_state, "confirmed");
    assert.equal(cleaned.machine_state.result.checkpoint_sha256, "d".repeat(64));

    const staleNotRequired = await save("succeeded", "not_required", { result: { cleanup_state: "not_required", loss: 0.1 } });
    assert.equal(staleNotRequired.machine_state.cleanup_state, "confirmed",
      "equal-rank but conflicting cleanup evidence preserves the persisted value");
    assert.equal(staleNotRequired.machine_state.result.cleanup_state, "confirmed");
    assert.equal(staleNotRequired.machine_state.result.loss, 0.2);

    const conflictingTerminal = await save("failed", "unknown");
    assert.equal(conflictingTerminal.machine_state.state, "succeeded");
    assert.equal(conflictingTerminal.machine_state.cleanup_state, "confirmed");
    await save("succeeded", "confirmed", { result: { metrics: { loss: 0.2 } } });
    const statusWithoutResult = await save("succeeded", "confirmed");
    assert.deepEqual(statusWithoutResult.machine_state.result, { cleanup_state: "confirmed", loss: 0.2,
      metrics: { loss: 0.2 }, checkpoint_sha256: "d".repeat(64) });
    const stored = await readDelegatedPlan({ DB: db }, owner, runId);
    assert.equal(stored.provider_state, "succeeded");
    assert.equal(JSON.parse(stored.provider_response_json).machine_state.cleanup_state, "confirmed");
  } finally { close(); }
});

test("not-required cleanup is not replaced by contradictory confirmed evidence", async () => {
  const { db, close } = database();
  const runId = "1".repeat(32);
  const save = (cleanupState) => persistProviderAdapterRunResponse({ DB: db }, "owner-a", runId,
    { status: "ok", machine_state: { run_id: runId, state: "failed", cleanup_state: cleanupState,
      result: { cleanup_state: cleanupState } } });
  try {
    await save("not_required");
    const conflicting = await save("confirmed");
    assert.equal(conflicting.machine_state.cleanup_state, "not_required");
    assert.equal(conflicting.machine_state.result.cleanup_state, "not_required");
  } finally { close(); }
});

test("result enrichment remains bounded and cannot replace the last saved observation on overflow", async () => {
  const { db, close } = database();
  const runId = "1".repeat(32);
  const save = (result) => persistProviderAdapterRunResponse({ DB: db }, "owner-a", runId,
    { status: "ok", machine_state: { run_id: runId, state: "succeeded",
      cleanup_state: "confirmed", result } });
  try {
    await save({ first: "a".repeat(40_000) });
    await assert.rejects(save({ second: "b".repeat(40_000) }),
      { message: "GATEWAY_DELEGATION_RESPONSE_TOO_LARGE" });
    const stored = await readDelegatedPlan({ DB: db }, "owner-a", runId);
    assert.deepEqual(Object.keys(JSON.parse(stored.provider_response_json).machine_state.result), ["first"]);
  } finally { close(); }
});

test("shared provider observation cases agree at the Worker persistence boundary", async () => {
  assert.equal(observationCases.schema_version, 1);
  for (const example of observationCases.valid) {
    const { db, close } = database(observationCases.expected_run_id);
    try {
      const machine = providerObservationFromCase(example, observationCases.expected_run_id);
      await persistProviderAdapterRunResponse({ DB: db }, "owner-a", observationCases.expected_run_id,
        { machine_state: machine });
    } finally { close(); }
  }
  for (const example of observationCases.invalid) {
    const { db, close } = database(observationCases.expected_run_id);
    try {
      const machine = providerObservationFromCase(example, observationCases.expected_run_id);
      await assert.rejects(persistProviderAdapterRunResponse({ DB: db }, "owner-a", observationCases.expected_run_id,
        { machine_state: machine }), { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" }, example.name);
    } finally { close(); }
  }
});
