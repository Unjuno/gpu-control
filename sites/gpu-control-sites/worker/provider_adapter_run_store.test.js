import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { createMigratedSitesDatabase } from "../test-support/migrated_sites_database.js";

import { readDelegatedPlan, persistProviderAdapterObservation, publicProviderAdapterResponse } from "./provider_adapter_run_store.js";
import { WORKLOADS } from "./workload_registry.js";
import { PUBLIC_CLEANUP_STATES, PUBLIC_RUN_STATES } from "./provider_lifecycle_contract.js";

const stateContract = JSON.parse(readFileSync(new URL("../contracts/provider-lifecycle-states.json", import.meta.url), "utf8"));
const observationCases = JSON.parse(readFileSync(new URL("../contracts/provider-observation-cases.json", import.meta.url), "utf8"));

function database() {
  const { sqlite, DB, close } = createMigratedSitesDatabase();
  const insert = sqlite.prepare(`INSERT INTO gateway_delegated_plans
    (id, owner_id, idempotency_key, fingerprint, workload, approved_plan_json, state, created_at, expires_at)
    VALUES (?, ?, ?, ?, ?, ?, 'submitted', 1, 9999999999)`);
  insert.run("1".repeat(32), "owner-a", "test-idempotency-key", "a".repeat(64),
    WORKLOADS.kaggle_training.id, "{}");
  return { db: DB, sqlite, close };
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
    await persistProviderAdapterObservation({ DB: db }, "owner-a", "1".repeat(32), response);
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
    await persistProviderAdapterObservation({ DB: db }, "owner-a", "1".repeat(32), response);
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
    await assert.rejects(persistProviderAdapterObservation({ DB: db }, "owner-a", "1".repeat(32),
      { machine_state: { provider_handle: [] } }), { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" });
    await assert.rejects(persistProviderAdapterObservation({ DB: db }, "owner-a", "1".repeat(32),
      { machine_state: { result: "x".repeat(64 * 1024) } }), { message: "GATEWAY_DELEGATION_RESPONSE_TOO_LARGE" });
    const stored = await readDelegatedPlan({ DB: db }, "owner-a", "1".repeat(32));
    assert.equal(stored.provider_state, null);
    assert.equal(stored.provider_response_json, null);
  } finally { close(); }
});

test("provider observation identity and lifecycle states are bound before persistence", async () => {
  const { db, close } = database();
  try {
    assert.deepEqual(PUBLIC_RUN_STATES, stateContract.public_run_states);
    assert.deepEqual(PUBLIC_CLEANUP_STATES, stateContract.public_cleanup_states);
    for (const state of PUBLIC_RUN_STATES) {
      await persistProviderAdapterObservation({ DB: db }, "owner-a", "1".repeat(32),
        { machine_state: { run_id: "1".repeat(32), state } });
      const stored = await readDelegatedPlan({ DB: db }, "owner-a", "1".repeat(32));
      assert.equal(stored.provider_state, state, state);
    }
    for (const cleanupState of PUBLIC_CLEANUP_STATES) {
      await persistProviderAdapterObservation({ DB: db }, "owner-a", "1".repeat(32),
        { machine_state: { run_id: "1".repeat(32), state: "running", cleanup_state: cleanupState } });
    }
    await assert.rejects(persistProviderAdapterObservation({ DB: db }, "owner-a", "1".repeat(32),
      { machine_state: { run_id: "2".repeat(32), state: "running" } }),
    { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" });
    await assert.rejects(persistProviderAdapterObservation({ DB: db }, "owner-a", "1".repeat(32),
      { machine_state: { run_id: "1".repeat(32), state: "running", cleanup_state: "provider_gone" } }),
    { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" });
    await assert.rejects(persistProviderAdapterObservation({ DB: db }, "owner-a", "1".repeat(32),
      { machine_state: { run_id: "1".repeat(32), state: "running", result: {
        run_id: "2".repeat(32), cleanup_state: "confirmed" } } }),
    { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" });
    await assert.rejects(persistProviderAdapterObservation({ DB: db }, "owner-a", "1".repeat(32),
      { machine_state: { run_id: "1".repeat(32), state: "running", result: {
        run_id: "1".repeat(32), cleanup_state: "provider_gone" } } }),
    { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" });
    await assert.rejects(persistProviderAdapterObservation({ DB: db }, "owner-a", "1".repeat(32),
      { machine_state: { run_id: "1".repeat(32), state: "provider_created" } }),
    { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" });
    await assert.rejects(persistProviderAdapterObservation({ DB: db }, "owner-a", "1".repeat(32),
      { machine_state: { run_id: "1".repeat(32), state: "claimed" } }),
    { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" });
  } finally { close(); }
});

test("shared provider observation cases agree at the Worker persistence boundary", async () => {
  assert.equal(observationCases.schema_version, 1);
  for (const example of observationCases.valid) {
    const { db, close } = database();
    try {
      const machine = { run_id: observationCases.expected_run_id, state: example.state };
      if (example.cleanup_state !== null) machine.result = { cleanup_state: example.cleanup_state };
      if (example.result_run_id !== null) machine.result = { ...machine.result, run_id: example.result_run_id };
      await persistProviderAdapterObservation({ DB: db }, "owner-a", observationCases.expected_run_id,
        { machine_state: machine });
    } finally { close(); }
  }
  for (const example of observationCases.invalid) {
    const { db, close } = database();
    try {
      const machine = { run_id: observationCases.expected_run_id, state: example.state };
      if (example.cleanup_state !== null) machine.result = { cleanup_state: example.cleanup_state };
      if (example.result_run_id !== null) machine.result = { ...machine.result, run_id: example.result_run_id };
      await assert.rejects(persistProviderAdapterObservation({ DB: db }, "owner-a", observationCases.expected_run_id,
        { machine_state: machine }), { message: "GATEWAY_DELEGATION_INVALID_RESPONSE" }, example.name);
    } finally { close(); }
  }
});
