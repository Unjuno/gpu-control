import assert from "node:assert/strict";
import test from "node:test";
import { createMigratedSitesDatabase } from "../test-support/migrated_sites_database.js";
import { claimGoogleColabExecution, completeGoogleColabExecution, createGoogleColabOperation,
  readGoogleColabOperation, transitionGoogleColabOperation } from "./google_colab_operation_store.js";
import { GOOGLE_COLAB_EXECUTION_CLAIM_LEASE_SECONDS } from "./google_colab_execution_limits.js";

function database() {
  const { sqlite, DB, close } = createMigratedSitesDatabase();
  const runId = "a".repeat(32), owner = "chat-owner", fingerprint = "b".repeat(64);
  sqlite.prepare(`INSERT INTO gateway_delegated_plans
    (id,owner_id,idempotency_key,fingerprint,workload,approved_plan_json,state,created_at,expires_at)
    VALUES (?,?,?,?,?,?,'prepared',?,?)`).run(runId, owner, "test-idempotency-key", fingerprint,
      "colab-owner-training", "{}", 100, 1000);
  return { db: DB, sqlite, close, runId, owner, fingerprint };
}

test("Colab operation creation is persisted before runtime allocation and exact retries reuse its request ID", async () => {
  const { db, close, owner, runId, fingerprint } = database();
  try {
    const input = { owner, runId, fingerprint, runtimeRequestId: "12345678-1234-4234-8234-123456789abc", now: 200 };
    const created = await createGoogleColabOperation(db, input);
    assert.equal(created.state, "runtime_create_pending");
    assert.equal((await createGoogleColabOperation(db, input)).runtime_request_id, input.runtimeRequestId);
    await assert.rejects(createGoogleColabOperation(db, { ...input,
      runtimeRequestId: "12345678-1234-4234-8234-123456789abd" }),
    { message: "GOOGLE_COLAB_OPERATION_NOT_CREATED" });
    assert.equal(await readGoogleColabOperation(db, "other-owner", runId, fingerprint), null);
  } finally { close(); }
});

test("Colab operation transitions are compare-and-set, identity-bound, and size bounded", async () => {
  const { db, close, owner, runId, fingerprint } = database();
  try {
    await createGoogleColabOperation(db, { owner, runId, fingerprint,
      runtimeRequestId: "12345678-1234-4234-8234-123456789abc", now: 200 });
    const ready = await transitionGoogleColabOperation(db, { owner, runId, fingerprint,
      fromState: "runtime_create_pending", toState: "runtime_ready", now: 201,
      patch: { runtime_name: "runtimes/gpu-control-run" } });
    assert.equal(ready, true);
    assert.equal(await transitionGoogleColabOperation(db, { owner, runId, fingerprint,
      fromState: "runtime_create_pending", toState: "runtime_ready", now: 202 }), false);
    assert.equal(await transitionGoogleColabOperation(db, { owner: "other-owner", runId, fingerprint,
      fromState: "runtime_ready", toState: "session_create_pending", now: 203 }), false);
    assert.equal(await transitionGoogleColabOperation(db, { owner, runId, fingerprint,
      fromState: "runtime_ready", toState: "session_create_pending", now: 203,
      patch: { session_name: "runtimes/gpu-control-run/sessions/run-1" } }), true);
    const executionId = "12345678-1234-4234-8234-123456789abc";
    const codeHash = "c".repeat(64);
    assert.equal(await transitionGoogleColabOperation(db, { owner, runId, fingerprint,
      fromState: "session_create_pending", toState: "execution_pending", now: 204,
      patch: { execution_id: executionId, execution_code_sha256: codeHash } }), true);
    await assert.rejects(transitionGoogleColabOperation(db, { owner, runId, fingerprint,
      fromState: "execution_pending", toState: "execution_pending", now: 205,
      patch: { execution_id: executionId, execution_code_sha256: codeHash } }),
    { message: "GOOGLE_COLAB_OPERATION_INVALID_TRANSITION" });
    await assert.rejects(transitionGoogleColabOperation(db, { owner, runId, fingerprint,
      fromState: "execution_pending", toState: "terminal", now: 207 }),
    { message: "GOOGLE_COLAB_OPERATION_INVALID_TRANSITION" });
    await assert.rejects(transitionGoogleColabOperation(db, { owner, runId, fingerprint,
      fromState: "execution_pending", toState: "execution_complete", now: 208 }),
    { message: "GOOGLE_COLAB_OPERATION_INVALID_TRANSITION" });
  } finally { close(); }
});

test("Colab execution lease is single-claim and expired attempts cannot be replayed", async () => {
  const { db, close, owner, runId, fingerprint } = database();
  try {
    await createGoogleColabOperation(db, { owner, runId, fingerprint,
      runtimeRequestId: "12345678-1234-4234-8234-123456789abc", now: 200 });
    await transitionGoogleColabOperation(db, { owner, runId, fingerprint,
      fromState: "runtime_create_pending", toState: "runtime_ready", now: 201,
      patch: { runtime_name: "runtimes/gpu-control-run" } });
    await transitionGoogleColabOperation(db, { owner, runId, fingerprint,
      fromState: "runtime_ready", toState: "session_create_pending", now: 202,
      patch: { session_name: "runtimes/gpu-control-run/sessions/gpu-control-run" } });
    await transitionGoogleColabOperation(db, { owner, runId, fingerprint,
      fromState: "session_create_pending", toState: "execution_pending", now: 203,
      patch: { execution_id: "12345678-1234-4234-8234-123456789abc",
        execution_code_sha256: "c".repeat(64) } });

    const first = await claimGoogleColabExecution(db, { owner, runId, fingerprint, now: 204 });
    assert.deepEqual(first, { claimed: true, claimedUntil: 204 + GOOGLE_COLAB_EXECUTION_CLAIM_LEASE_SECONDS });
    assert.deepEqual(await claimGoogleColabExecution(db, { owner, runId, fingerprint, now: 204 }),
      { claimed: false, claimedUntil: first.claimedUntil });
    assert.deepEqual(await claimGoogleColabExecution(db, { owner, runId, fingerprint, now: first.claimedUntil - 1 }),
      { claimed: false, claimedUntil: first.claimedUntil });

    const expired = await claimGoogleColabExecution(db, { owner, runId, fingerprint, now: first.claimedUntil });
    assert.deepEqual(expired, { claimed: false, claimedUntil: first.claimedUntil },
      "an expired execution attempt is uncertain and cannot be submitted again");
    const untrustedOutcome = { schema_version: 1, outcome: "untrusted",
      error_code: "GOOGLE_COLAB_EXECUTION_RESULT_INVALID" };
    assert.equal(await completeGoogleColabExecution(db, { owner, runId, fingerprint,
      claimedUntil: first.claimedUntil, result: untrustedOutcome, now: first.claimedUntil + 1 }), false,
    "an expired request cannot persist a late receipt");
    assert.equal(await transitionGoogleColabOperation(db, { owner, runId, fingerprint,
      fromState: "execution_pending", toState: "cleanup_pending", now: first.claimedUntil + 1,
      patch: { execution_result_json: untrustedOutcome } }), true);
    assert.equal(await completeGoogleColabExecution(db, { owner, runId, fingerprint,
      claimedUntil: first.claimedUntil, result: untrustedOutcome, now: first.claimedUntil + 2 }), false);
    const completed = await readGoogleColabOperation(db, owner, runId, fingerprint);
    assert.equal(completed.state, "cleanup_pending");
    assert.equal(completed.execution_claimed_until, null);
    assert.deepEqual(JSON.parse(completed.execution_result_json), untrustedOutcome);
    assert.equal((await claimGoogleColabExecution(db, { owner, runId, fingerprint, now: first.claimedUntil + 3 })).claimed,
      false, "an expired operation cannot be claimed again");
  } finally { close(); }
});
