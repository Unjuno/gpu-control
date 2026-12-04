import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import test from "node:test";
import { createMigratedSitesDatabase } from "../test-support/migrated_sites_database.js";
import { canonicalJson } from "./canonical_json.js";
import { createGoogleColabOperation, readGoogleColabOperation } from "./google_colab_operation_store.js";
import { googleColabRunTool, submitGoogleColabExperiment } from "./google_colab_lifecycle.js";
import { encryptGoogleColabOperationData } from "./google_colab_connection.js";
import { buildGoogleColabExecutionCode } from "./google_colab_execution_code.js";
import { sha256Hex } from "./sha256.js";

const owner = "colab-lifecycle-owner";
const runId = "a".repeat(32);
const fingerprint = "b".repeat(64);
const cancelRunId = "f".repeat(32);
const cancelFingerprint = "1".repeat(64);
const lateCancelRunId = "9".repeat(32);
const lateCancelFingerprint = "8".repeat(64);
const missingRunId = "e".repeat(32);
const missingFingerprint = "2".repeat(64);
const runtimeRequestId = "12345678-1234-4234-8234-123456789abc";
const runtimeName = `runtimes/gpu-control-${runId.slice(0, 24)}`;
const sessionName = `${runtimeName}/sessions/gpu-control-${runId.slice(0, 24)}`;
const manifest = { schema_version: 1, task: "train", entrypoint: "train.py", python_version: "3.11",
  dependencies_lock: "requirements.lock", gpu_profiles: ["T4"], outputs: ["metrics.json", "checkpoints/final.pt"] };
const plan = { schema_version: 2, workload: "owner-selected-colab-training-v1", provider: "google_colab",
  repository: "owner/model", source_sha: "c".repeat(40), manifest_path: ".gpu-control/experiment.json",
  manifest_sha256: "d".repeat(64), manifest, dependencies_lock_sha256: "e".repeat(64), runtime_seconds: 60,
  runtime_spec: { variant: "VARIANT_GPU", accelerator: "T4", shape: "SHAPE_STANDARD" },
  cost_classification: "QUOTA_UNKNOWN", known_cost_usd: null, max_cost_usd: null,
  positive_compute_units_attestation_required: true, positive_compute_units_verified: false,
  paid_fallback_allowed: false, automatic_top_up_allowed: false, network_egress: "unrestricted",
  private_data_allowed: false, provider_credentials_allowed: false, runtime_deletion_authorized_by_submit: true };

function base64url(bytes) {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/g, "");
}

async function encryptedRefreshToken(keyBytes) {
  const key = await crypto.subtle.importKey("raw", keyBytes, { name: "AES-GCM" }, false, ["encrypt"]);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ciphertext = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, key,
    new TextEncoder().encode("refresh-token-for-test-only"));
  return { refresh_token_ciphertext: base64url(new Uint8Array(ciphertext)), refresh_token_iv: base64url(iv) };
}

function insertPlan(sqlite, id, ownerId, fingerprint, approvedPlan, {
  state = "prepared", expiresAt = 5000, submitAttemptedAt = null, providerState = "running",
} = {}) {
  sqlite.prepare(`INSERT INTO gateway_delegated_plans
    (id,owner_id,idempotency_key,fingerprint,workload,approved_plan_json,state,created_at,
     expires_at,submit_attempted_at,provider_state)
    VALUES (?,?,?,?,?,?,?,1,?,?,?)`)
    .run(id, ownerId, id, fingerprint, approvedPlan.workload, canonicalJson(approvedPlan),
      state, expiresAt, submitAttemptedAt, providerState);
}

function mcpResponse(id, structuredContent) {
  return Response.json({ jsonrpc: "2.0", id, result: { structuredContent } });
}

test("Colab recovers create and cleanup response loss without rerunning or confirming early", async () => {
  const { DB: db, sqlite, close } = createMigratedSitesDatabase();
  try {
    insertPlan(sqlite, runId, owner, fingerprint, plan);
    const encryptionKey = crypto.getRandomValues(new Uint8Array(32));
    const sealedToken = await encryptedRefreshToken(encryptionKey);
    await sqlite.prepare(`INSERT INTO google_colab_accounts
      (owner_id,google_subject_id,account_email,refresh_token_ciphertext,refresh_token_iv,connected_at,updated_at)
      VALUES (?,?,?,?,?,1,1)`)
      .run(owner, "google-subject", "owner@example.com", sealedToken.refresh_token_ciphertext,
        sealedToken.refresh_token_iv);
    const env = { DB: db,
      GOOGLE_COLAB_OAUTH_CLIENT_ID: "client-id-for-test",
      GOOGLE_COLAB_OAUTH_CLIENT_SECRET: "client-secret-for-test-only",
      GOOGLE_COLAB_OAUTH_CALLBACK_URL: "https://gpu-control-sites.unjuno.chatgpt.site/google/oauth/callback",
      GOOGLE_COLAB_TOKEN_ENCRYPTION_KEY: base64url(encryptionKey),
      BUCKET: { async put() {}, async get() {} } };
    await createGoogleColabOperation(db, { owner, runId, fingerprint, runtimeRequestId, now: 100 });
    await sqlite.prepare("UPDATE gateway_delegated_plans SET state='submitted' WHERE owner_id=? AND id=?")
      .run(owner, runId);

    const runtimeRequests = [];
    const providerResources = new Map();
    let createCalls = 0;
    let executionCalls = 0;
    const liveClock = [102];
    let executionLeaseAtProviderCall = null;
    let deleteCalls = 0;
    let cancelDeleteCalls = 0;
    const fetchImpl = async (url, init = {}) => {
      if (new URL(url).hostname === "oauth2.googleapis.com") {
        return Response.json({ access_token: "access-token-for-test", expires_in: 3600 });
      }
      const request = JSON.parse(init.body);
      const { name, arguments: args } = request.params;
      if (name === "create_runtime") {
        createCalls += 1;
        runtimeRequests.push(args.requestId);
        let runtime = providerResources.get(args.requestId);
        if (!runtime) {
          runtime = { name: runtimeName, runtimeSpec: plan.runtime_spec,
            connectionInfo: { token: "runtime-token-for-test", expireTime: "2099-01-01T00:00:00Z",
              url: "https://colab.googleusercontent.com/runtime" } };
          providerResources.set(args.requestId, runtime);
        }
        if (createCalls === 1) throw new TypeError("provider created runtime but response was lost");
        liveClock[0] = 700;
        return mcpResponse(request.id, { runtime });
      }
      if (name === "create_session") {
        liveClock[0] = 800;
        return mcpResponse(request.id, { session: { name: sessionName } });
      }
      if (name === "execute_code") {
        executionCalls += 1;
        executionLeaseAtProviderCall = sqlite.prepare(
          "SELECT execution_claimed_until FROM google_colab_run_operations WHERE run_id=?").get(runId)
          .execution_claimed_until;
        const receipt = { run_id: runId, repository: plan.repository, commit: plan.source_sha,
          state: "failed", elapsed_seconds: 1, artifacts: [], metrics: null, gpu: null,
          exit_code: 1, error_code: "COLAB_EXECUTION_FAILED" };
        return mcpResponse(request.id, { session: args.session, executionId: args.executionId,
          executionCount: 1, stdout: `GPU_CONTROL_RECEIPT:${JSON.stringify(receipt)}`,
          stderr: "", result: "", outputTruncated: false });
      }
      if (name === "delete_runtime") {
        if (args.name === `runtimes/gpu-control-${cancelRunId.slice(0, 24)}` ||
            args.name === `runtimes/gpu-control-${lateCancelRunId.slice(0, 24)}`) {
          cancelDeleteCalls += 1;
          return mcpResponse(request.id, cancelDeleteCalls % 2 === 1 ? { deleted: false } : {});
        }
        deleteCalls += 1;
        return mcpResponse(request.id, deleteCalls === 1 ? { deleted: false } : {});
      }
      if (name === "list_runtimes") return mcpResponse(request.id, {
        runtimes: [{ name: `runtimes/gpu-control-${cancelRunId.slice(0, 24)}` }],
      });
      throw new Error(`unexpected Colab tool: ${name}`);
    };

    const first = await googleColabRunTool(env, owner, "experiment_status", runId,
      { fetchImpl, now: 101 });
    assert.equal(first.machine_state.state, "uncertain");
    assert.equal(first.machine_state.operation_state, "runtime_create_pending");
    assert.equal((await readGoogleColabOperation(db, owner, runId, fingerprint)).state,
      "runtime_create_pending");

    const recovered = await googleColabRunTool(env, owner, "experiment_status", runId,
      { fetchImpl, now: 102, clock: () => liveClock[0] });
    assert.equal(recovered.machine_state.state, "uncertain");
    assert.equal(recovered.machine_state.cleanup_state, "unknown");
    assert.equal(recovered.machine_state.operation_state, "cleanup_pending");
    assert.equal((await readGoogleColabOperation(db, owner, runId, fingerprint)).state, "cleanup_pending");
    assert.equal(executionCalls, 1, "execution is not replayed while cleanup is pending");
    assert.equal(executionLeaseAtProviderCall, 1430,
      "the execution lease starts after runtime and session provisioning, not at request entry");

    const cleaned = await googleColabRunTool(env, owner, "experiment_status", runId,
      { fetchImpl, now: 103 });
    assert.equal(cleaned.machine_state.state, "failed");
    assert.equal(cleaned.machine_state.cleanup_state, "confirmed");
    assert.equal(cleaned.machine_state.runtime_deleted, true);
    assert.equal(createCalls, 2, "the exact runtime create operation is retried after a lost response");
    assert.deepEqual(runtimeRequests, [runtimeRequestId, runtimeRequestId]);
    assert.equal(providerResources.size, 1, "the same provider request identity resolves one runtime");
    assert.equal(executionCalls, 1);
    assert.equal(deleteCalls, 2, "cleanup retries until Google's empty success response is observed");
    assert.equal((await readGoogleColabOperation(db, owner, runId, fingerprint)).state, "terminal");

    insertPlan(sqlite, cancelRunId, owner, cancelFingerprint, plan);
    await createGoogleColabOperation(db, { owner, runId: cancelRunId, fingerprint: cancelFingerprint,
      runtimeRequestId: "22345678-1234-4234-8234-123456789abc", now: 104 });
    await sqlite.prepare("UPDATE gateway_delegated_plans SET state='submitted' WHERE owner_id=? AND id=?")
      .run(owner, cancelRunId);

    const cancelPending = await googleColabRunTool(env, owner, "experiment_cancel", cancelRunId,
      { fetchImpl, now: 105 });
    assert.equal(cancelPending.machine_state.state, "cancelling");
    assert.equal(cancelPending.machine_state.cleanup_state, "unknown");
    assert.equal((await readGoogleColabOperation(db, owner, cancelRunId, cancelFingerprint)).state, "cleanup_pending");
    assert.equal(cancelDeleteCalls, 1);
    assert.equal((await sqlite.prepare("SELECT cancelled_at FROM gateway_delegated_plans WHERE owner_id=? AND id=?")
      .get(owner, cancelRunId)).cancelled_at, 105, "cancel intent is durable before provider cleanup succeeds");

    const cancelled = await googleColabRunTool(env, owner, "experiment_status", cancelRunId,
      { fetchImpl, now: 106 });
    assert.equal(cancelled.machine_state.state, "cancelled");
    assert.equal(cancelled.machine_state.cleanup_state, "confirmed");
    assert.equal(cancelled.machine_state.runtime_deleted, true);
    assert.equal(cancelDeleteCalls, 2);
    assert.equal((await readGoogleColabOperation(db, owner, cancelRunId, cancelFingerprint)).state, "terminal");
    assert.equal(executionCalls, 1, "status after cancellation retries cleanup and never resumes code execution");

    insertPlan(sqlite, lateCancelRunId, owner, lateCancelFingerprint, plan);
    await createGoogleColabOperation(db, { owner, runId: lateCancelRunId, fingerprint: lateCancelFingerprint,
      runtimeRequestId: "32345678-1234-4234-8234-123456789abc", now: 107 });
    await sqlite.prepare("UPDATE gateway_delegated_plans SET state='submitted', submit_attempted_at=107 WHERE owner_id=? AND id=?")
      .run(owner, lateCancelRunId);
    await sqlite.prepare(`UPDATE google_colab_run_operations SET state='execution_pending', runtime_name=?,
      session_name=?, execution_id=?, execution_code_sha256=? WHERE run_id=?`)
      .run(`runtimes/gpu-control-${lateCancelRunId.slice(0, 24)}`,
        `runtimes/gpu-control-${lateCancelRunId.slice(0, 24)}/sessions/gpu-control-${lateCancelRunId.slice(0, 24)}`,
        "42345678-1234-4234-8234-123456789abc", "a".repeat(64), lateCancelRunId);
    const lateCancelPending = await googleColabRunTool(env, owner, "experiment_cancel", lateCancelRunId,
      { fetchImpl, now: 108 });
    assert.equal(lateCancelPending.machine_state.state, "cancelling");
    assert.equal((await readGoogleColabOperation(db, owner, lateCancelRunId, lateCancelFingerprint)).state,
      "cleanup_pending");
    const lateCancelled = await googleColabRunTool(env, owner, "experiment_status", lateCancelRunId,
      { fetchImpl, now: 109 });
    assert.equal(lateCancelled.machine_state.state, "cancelled");
    assert.equal(executionCalls, 1, "execution_pending cancellation retry only deletes the runtime");

    insertPlan(sqlite, missingRunId, owner, missingFingerprint, plan,
      { state: "submitted", submitAttemptedAt: 107 });
    let providerToolCalls = 0;
    const originalFetch = fetchImpl;
    const countedFetch = async (...args) => {
      if (new URL(args[0]).hostname !== "oauth2.googleapis.com") providerToolCalls += 1;
      return originalFetch(...args);
    };
    const before = providerToolCalls;
    const missingStatus = await googleColabRunTool(env, owner, "experiment_status", missingRunId,
      { fetchImpl: countedFetch, now: 108 });
    assert.equal(missingStatus.machine_state.state, "uncertain");
    assert.equal(missingStatus.machine_state.cleanup_state, "unknown");
    assert.equal(missingStatus.blocking_reason, "GOOGLE_COLAB_OPERATION_RECORD_MISSING");
    assert.equal(missingStatus.machine_state.operation_state, "missing");
    assert.equal(missingStatus.machine_state.provider_resource_created, "unknown");
    const missingCancel = await googleColabRunTool(env, owner, "experiment_cancel", missingRunId,
      { fetchImpl: countedFetch, now: 109 });
    assert.equal(missingCancel.machine_state.state, "uncertain");
    assert.equal(missingCancel.blocking_reason, "GOOGLE_COLAB_OPERATION_RECORD_MISSING");
    assert.equal((await sqlite.prepare("SELECT cancelled_at FROM gateway_delegated_plans WHERE owner_id=? AND id=?")
      .get(owner, missingRunId)).cancelled_at, 109, "missing journal still keeps a durable cancel intent");
    const missingAfterCancel = await googleColabRunTool(env, owner, "experiment_status", missingRunId,
      { fetchImpl: countedFetch, now: 110 });
    assert.equal(missingAfterCancel.machine_state.state, "uncertain");
    assert.equal(missingAfterCancel.blocking_reason, "GOOGLE_COLAB_OPERATION_RECORD_MISSING");
    const missingSubmit = await submitGoogleColabExperiment(env, owner, {
      run_id: missingRunId, plan_fingerprint: missingFingerprint, provider_approved_plan: plan,
    }, { fetchImpl: countedFetch, now: 110 });
    assert.equal(missingSubmit.machine_state.state, "uncertain");
    assert.equal(missingSubmit.blocking_reason, "GOOGLE_COLAB_OPERATION_RECORD_MISSING");
    assert.equal(providerToolCalls, before, "a missing submitted journal never calls Colab or creates another runtime");
  } finally {
    close();
  }
});

test("Colab identity mismatches fail closed before provider access", async (t) => {
  const cases = [
    {
      name: "runtime",
      runId: "3".repeat(32),
      fingerprint: "4".repeat(64),
      expectedBlocker: "COLAB_RUNTIME_IDENTITY_MISMATCH",
      state: "runtime_ready",
      operationPatch: { runtime_name: "runtimes/gpu-control-another-run" },
    },
    {
      name: "session",
      runId: "5".repeat(32),
      fingerprint: "6".repeat(64),
      expectedBlocker: "COLAB_SESSION_IDENTITY_MISMATCH",
      state: "execution_pending",
      operationPatch: {
        runtime_name: `runtimes/gpu-control-${"5".repeat(24)}`,
        session_name: "runtimes/gpu-control-another-run/sessions/gpu-control-another-run",
        execution_id: "42345678-1234-4234-8234-123456789abc",
        execution_code_sha256: "a".repeat(64),
      },
    },
  ];

  for (const scenario of cases) {
    await t.test(`${scenario.name} identity`, async () => {
      const { DB: db, sqlite, close } = createMigratedSitesDatabase();
      try {
        insertPlan(sqlite, scenario.runId, owner, scenario.fingerprint, plan);
        await createGoogleColabOperation(db, {
          owner,
          runId: scenario.runId,
          fingerprint: scenario.fingerprint,
          runtimeRequestId: "52345678-1234-4234-8234-123456789abc",
          now: 100,
        });
        await sqlite.prepare(`UPDATE gateway_delegated_plans
          SET state='submitted', submit_attempted_at=200 WHERE owner_id=? AND id=?`)
          .run(owner, scenario.runId);
        await db.prepare(`UPDATE google_colab_run_operations SET state=?, ${Object.keys(scenario.operationPatch)
          .map((column) => `${column}=?`).join(", ")} WHERE run_id=?`)
          .bind(scenario.state, ...Object.values(scenario.operationPatch), scenario.runId).run();

        let providerCalls = 0;
        const response = await googleColabRunTool({ DB: db }, owner, "experiment_status", scenario.runId, {
          fetchImpl: async () => { providerCalls += 1; throw new Error("provider must not be called"); },
          now: 201,
        });

        assert.equal(response.blocking_reason, scenario.expectedBlocker);
        assert.equal(response.machine_state.state, "uncertain");
        assert.equal(response.machine_state.cleanup_state, "unknown");
        assert.equal(providerCalls, 0);
        const operation = await readGoogleColabOperation(db, owner, scenario.runId, scenario.fingerprint);
        assert.equal(operation.state, scenario.state, "identity mismatch must not advance the journal");
        assert.equal((await db.prepare("SELECT provider_state FROM gateway_delegated_plans WHERE id=?")
          .bind(scenario.runId).first()).provider_state, "running");

        if (scenario.name === "runtime") {
          const cancelled = await googleColabRunTool({ DB: db }, owner, "experiment_cancel", scenario.runId, {
            fetchImpl: async () => { providerCalls += 1; throw new Error("foreign runtime must not be deleted"); },
            now: 202,
          });
          assert.equal(cancelled.blocking_reason, scenario.expectedBlocker);
          assert.equal(cancelled.machine_state.state, "uncertain");
          assert.equal(cancelled.machine_state.cleanup_state, "unknown");
          assert.equal(providerCalls, 0, "cancel must never delete a runtime whose identity does not match this run");
          assert.equal((await readGoogleColabOperation(db, owner, scenario.runId, scenario.fingerprint)).state,
            "cleanup_pending", "cancel intent remains durable while foreign resource cleanup is fenced");
          assert.equal((await db.prepare("SELECT cancelled_at FROM gateway_delegated_plans WHERE id=?")
            .bind(scenario.runId).first()).cancelled_at, 202);
        }
      } finally {
        close();
      }
    });
  }
});

test("Colab does not replay code after receiving an untrusted terminal receipt", async () => {
  const { DB: db, sqlite, close } = createMigratedSitesDatabase();
  const runId = "7".repeat(32);
  const planFingerprint = "8".repeat(64);
  const executionId = "62345678-1234-4234-8234-123456789abc";
  const executionRuntimeName = `runtimes/gpu-control-${runId.slice(0, 24)}`;
  const executionSessionName = `${executionRuntimeName}/sessions/gpu-control-${runId.slice(0, 24)}`;
  try {
    insertPlan(sqlite, runId, owner, planFingerprint, plan);
    const encryptionKey = crypto.getRandomValues(new Uint8Array(32));
    const sealedToken = await encryptedRefreshToken(encryptionKey);
    await db.prepare(`INSERT INTO google_colab_accounts
      (owner_id,google_subject_id,account_email,refresh_token_ciphertext,refresh_token_iv,connected_at,updated_at)
      VALUES (?,?,?,?,?,1,1)`)
      .bind(owner, "google-subject", "owner@example.com", sealedToken.refresh_token_ciphertext,
        sealedToken.refresh_token_iv).run();
    const env = { DB: db,
      GOOGLE_COLAB_OAUTH_CLIENT_ID: "client-id-for-test",
      GOOGLE_COLAB_OAUTH_CLIENT_SECRET: "client-secret-for-test-only",
      GOOGLE_COLAB_OAUTH_CALLBACK_URL: "https://gpu-control-sites.unjuno.chatgpt.site/google/oauth/callback",
      GOOGLE_COLAB_TOKEN_ENCRYPTION_KEY: base64url(encryptionKey) };
    await createGoogleColabOperation(db, { owner, runId, fingerprint: planFingerprint,
      runtimeRequestId: "72345678-1234-4234-8234-123456789abc", now: 100 });
    await db.prepare(`UPDATE gateway_delegated_plans SET state='submitted', submit_attempted_at=100
      WHERE owner_id=? AND id=?`).bind(owner, runId).run();
    const executionCode = buildGoogleColabExecutionCode({ runId, repository: plan.repository,
      commit: plan.source_sha, visibility: "public", manifest: plan.manifest,
      runtimeSeconds: plan.runtime_seconds, accelerator: plan.runtime_spec.accelerator });
    const sealedConnection = await encryptGoogleColabOperationData(env, owner, runId, planFingerprint, {
      token: "runtime-token-for-test", expireTime: "2099-01-01T00:00:00Z",
      url: "https://colab.googleusercontent.com/runtime" });
    await db.prepare(`UPDATE google_colab_run_operations SET state='execution_pending', runtime_name=?,
      session_name=?, connection_ciphertext=?, connection_iv=?, execution_id=?, execution_code_sha256=?
      WHERE run_id=?`).bind(executionRuntimeName, executionSessionName,
      sealedConnection.ciphertext, sealedConnection.iv, executionId, await sha256Hex(executionCode), runId).run();

    let executeCalls = 0;
    let deleteCalls = 0;
    let signalExecutionStarted;
    let releaseExecution;
    const executionStarted = new Promise((resolve) => { signalExecutionStarted = resolve; });
    const executionGate = new Promise((resolve) => { releaseExecution = resolve; });
    const fetchImpl = async (url, init = {}) => {
      if (new URL(url).hostname === "oauth2.googleapis.com") {
        return Response.json({ access_token: "access-token-for-test", expires_in: 3600 });
      }
      const request = JSON.parse(init.body);
      const { name, arguments: args } = request.params;
      if (name === "execute_code") {
        executeCalls += 1;
        signalExecutionStarted();
        await executionGate;
        const untrustedReceipt = { run_id: "9".repeat(32), repository: plan.repository,
          commit: plan.source_sha, state: "failed", elapsed_seconds: 1, artifacts: [],
          metrics: null, gpu: null, exit_code: 1, error_code: "COLAB_EXECUTION_FAILED" };
        return mcpResponse(request.id, { session: args.session, executionId: args.executionId,
          executionCount: executeCalls, stdout: `GPU_CONTROL_RECEIPT:${JSON.stringify(untrustedReceipt)}`,
          stderr: "", result: "", outputTruncated: false });
      }
      if (name === "delete_runtime") {
        deleteCalls += 1;
        return mcpResponse(request.id, {});
      }
      throw new Error(`unexpected Colab tool: ${name}`);
    };

    const firstPromise = googleColabRunTool(env, owner, "experiment_status", runId,
      { fetchImpl, now: 101 });
    await executionStarted;
    const concurrent = await googleColabRunTool(env, owner, "experiment_status", runId,
      { fetchImpl, now: 102 });
    assert.equal(concurrent.blocking_reason, "COLAB_EXECUTION_IN_PROGRESS");
    assert.equal(executeCalls, 1, "a concurrent status request cannot queue a second non-idempotent execution");
    releaseExecution();
    const first = await firstPromise;
    const repeated = await googleColabRunTool(env, owner, "experiment_status", runId,
      { fetchImpl, now: 103 });

    assert.equal(first.machine_state.state, "uncertain");
    assert.equal(first.machine_state.cleanup_state, "confirmed");
    assert.equal(first.blocking_reason, "GOOGLE_COLAB_EXECUTION_OUTCOME_UNCONFIRMED");
    assert.deepEqual(repeated, first, "the persisted uncertain outcome is stable on later status reads");
    assert.equal(executeCalls, 1, "a completed but untrusted execution response must never replay user code");
    assert.equal(deleteCalls, 1, "the run-owned runtime is cleaned once before the uncertain result is final");
    assert.equal((await readGoogleColabOperation(db, owner, runId, planFingerprint)).state, "terminal");
  } finally {
    close();
  }
});

test("Colab execution lease starts after slow runtime provisioning and remains valid during execution", async () => {
  const { DB: db, sqlite, close } = createMigratedSitesDatabase();
  const runId = "2".repeat(32);
  const planFingerprint = "3".repeat(64);
  const executionRuntimeName = `runtimes/gpu-control-${runId.slice(0, 24)}`;
  const executionSessionName = `${executionRuntimeName}/sessions/gpu-control-${runId.slice(0, 24)}`;
  let now = 100;
  try {
    insertPlan(sqlite, runId, owner, planFingerprint, plan);
    const encryptionKey = crypto.getRandomValues(new Uint8Array(32));
    const sealedToken = await encryptedRefreshToken(encryptionKey);
    await db.prepare(`INSERT INTO google_colab_accounts
      (owner_id,google_subject_id,account_email,refresh_token_ciphertext,refresh_token_iv,connected_at,updated_at)
      VALUES (?,?,?,?,?,1,1)`)
      .bind(owner, "google-subject", "owner@example.com", sealedToken.refresh_token_ciphertext,
        sealedToken.refresh_token_iv).run();
    const env = { DB: db,
      GOOGLE_COLAB_OAUTH_CLIENT_ID: "client-id-for-test",
      GOOGLE_COLAB_OAUTH_CLIENT_SECRET: "client-secret-for-test-only",
      GOOGLE_COLAB_OAUTH_CALLBACK_URL: "https://gpu-control-sites.unjuno.chatgpt.site/google/oauth/callback",
      GOOGLE_COLAB_TOKEN_ENCRYPTION_KEY: base64url(encryptionKey) };
    await createGoogleColabOperation(db, { owner, runId, fingerprint: planFingerprint,
      runtimeRequestId: "82345678-1234-4234-8234-123456789abc", now });
    await db.prepare(`UPDATE gateway_delegated_plans SET state='submitted', submit_attempted_at=100
      WHERE owner_id=? AND id=?`).bind(owner, runId).run();

    let executeCalls = 0;
    let deleteCalls = 0;
    let signalExecutionStarted;
    let releaseExecution;
    const executionStarted = new Promise((resolve) => { signalExecutionStarted = resolve; });
    const executionGate = new Promise((resolve) => { releaseExecution = resolve; });
    const fetchImpl = async (url, init = {}) => {
      if (new URL(url).hostname === "oauth2.googleapis.com") {
        return Response.json({ access_token: "access-token-for-test", expires_in: 3600 });
      }
      const request = JSON.parse(init.body);
      const { name, arguments: args } = request.params;
      if (name === "create_runtime") {
        now += 500;
        return mcpResponse(request.id, { runtime: { name: executionRuntimeName,
          runtimeSpec: plan.runtime_spec, connectionInfo: { token: "runtime-token-for-test",
            expireTime: "2099-01-01T00:00:00Z", url: "https://colab.googleusercontent.com/runtime" } } });
      }
      if (name === "create_session") return mcpResponse(request.id, {
        session: { name: executionSessionName },
      });
      if (name === "execute_code") {
        executeCalls += 1;
        now += 131;
        signalExecutionStarted();
        await executionGate;
        const receipt = { run_id: runId, repository: plan.repository, commit: plan.source_sha,
          state: "failed", elapsed_seconds: 1, artifacts: [], metrics: null, gpu: null,
          exit_code: 1, error_code: "COLAB_EXECUTION_FAILED" };
        return mcpResponse(request.id, { session: args.session, executionId: args.executionId,
          executionCount: 1, stdout: `GPU_CONTROL_RECEIPT:${JSON.stringify(receipt)}`,
          stderr: "", result: "", outputTruncated: false });
      }
      if (name === "delete_runtime") {
        deleteCalls += 1;
        return mcpResponse(request.id, {});
      }
      throw new Error(`unexpected Colab tool: ${name}`);
    };

    const firstPromise = googleColabRunTool(env, owner, "experiment_status", runId,
      { fetchImpl, clock: () => now });
    await executionStarted;
    const concurrent = await googleColabRunTool(env, owner, "experiment_status", runId,
      { fetchImpl, clock: () => now });
    assert.equal(now, 731, "the simulated execution follows 500 seconds of runtime provisioning");
    assert.equal(concurrent.blocking_reason, "COLAB_EXECUTION_IN_PROGRESS");
    assert.equal((await readGoogleColabOperation(db, owner, runId, planFingerprint)).state,
      "execution_pending", "slow startup must not expire the execution lease");
    assert.equal(deleteCalls, 0, "status must not delete the runtime while execution remains inside its lease");

    releaseExecution();
    const completed = await firstPromise;
    assert.equal(completed.machine_state.state, "failed");
    assert.equal(completed.machine_state.cleanup_state, "confirmed");
    assert.equal(executeCalls, 1, "execution remains single-submit");
    assert.equal(deleteCalls, 1, "cleanup follows the completed provider response");
  } finally {
    close();
  }
});

test("Colab cleans up an expired ambiguous execution without submitting it again", async () => {
  const { DB: db, sqlite, close } = createMigratedSitesDatabase();
  const runId = "6".repeat(32);
  const planFingerprint = "5".repeat(64);
  const executionId = "52345678-1234-4234-8234-123456789abc";
  const expiredAt = 730;
  const executionRuntimeName = `runtimes/gpu-control-${runId.slice(0, 24)}`;
  const executionSessionName = `${executionRuntimeName}/sessions/gpu-control-${runId.slice(0, 24)}`;
  try {
    insertPlan(sqlite, runId, owner, planFingerprint, plan);
    const encryptionKey = crypto.getRandomValues(new Uint8Array(32));
    const sealedToken = await encryptedRefreshToken(encryptionKey);
    await db.prepare(`INSERT INTO google_colab_accounts
      (owner_id,google_subject_id,account_email,refresh_token_ciphertext,refresh_token_iv,connected_at,updated_at)
      VALUES (?,?,?,?,?,1,1)`)
      .bind(owner, "google-subject", "owner@example.com", sealedToken.refresh_token_ciphertext,
        sealedToken.refresh_token_iv).run();
    const env = { DB: db,
      GOOGLE_COLAB_OAUTH_CLIENT_ID: "client-id-for-test",
      GOOGLE_COLAB_OAUTH_CLIENT_SECRET: "client-secret-for-test-only",
      GOOGLE_COLAB_OAUTH_CALLBACK_URL: "https://gpu-control-sites.unjuno.chatgpt.site/google/oauth/callback",
      GOOGLE_COLAB_TOKEN_ENCRYPTION_KEY: base64url(encryptionKey) };
    await createGoogleColabOperation(db, { owner, runId, fingerprint: planFingerprint,
      runtimeRequestId: "52345678-1234-4234-8234-123456789abd", now: 100 });
    await db.prepare(`UPDATE gateway_delegated_plans SET state='submitted', submit_attempted_at=100
      WHERE owner_id=? AND id=?`).bind(owner, runId).run();
    const executionCode = buildGoogleColabExecutionCode({ runId, repository: plan.repository,
      commit: plan.source_sha, visibility: "public", manifest: plan.manifest,
      runtimeSeconds: plan.runtime_seconds, accelerator: plan.runtime_spec.accelerator });
    const sealedConnection = await encryptGoogleColabOperationData(env, owner, runId, planFingerprint, {
      token: "runtime-token-for-test", expireTime: "2099-01-01T00:00:00Z",
      url: "https://colab.googleusercontent.com/runtime" });
    await db.prepare(`UPDATE google_colab_run_operations SET state='execution_pending', runtime_name=?,
      session_name=?, connection_ciphertext=?, connection_iv=?, execution_id=?, execution_code_sha256=?,
      execution_claimed_until=? WHERE run_id=?`)
      .bind(executionRuntimeName, executionSessionName, sealedConnection.ciphertext, sealedConnection.iv,
        executionId, await sha256Hex(executionCode), expiredAt, runId).run();

    let executeCalls = 0;
    let deleteCalls = 0;
    const fetchImpl = async (url, init = {}) => {
      if (new URL(url).hostname === "oauth2.googleapis.com") {
        return Response.json({ access_token: "access-token-for-test", expires_in: 3600 });
      }
      const request = JSON.parse(init.body);
      const { name, arguments: args } = request.params;
      if (name === "execute_code") {
        executeCalls += 1;
        throw new Error("expired execution must not be resubmitted");
      }
      if (name === "delete_runtime") {
        deleteCalls += 1;
        assert.equal(args.name, executionRuntimeName, "cleanup stays bound to this run's runtime");
        return mcpResponse(request.id, {});
      }
      throw new Error(`unexpected Colab tool: ${name}`);
    };

    const first = await googleColabRunTool(env, owner, "experiment_status", runId,
      { fetchImpl, now: expiredAt + 1 });
    const repeated = await googleColabRunTool(env, owner, "experiment_status", runId,
      { fetchImpl, now: expiredAt + 2 });
    assert.equal(first.machine_state.state, "uncertain");
    assert.equal(first.machine_state.cleanup_state, "confirmed");
    assert.equal(first.blocking_reason, "GOOGLE_COLAB_EXECUTION_OUTCOME_UNCONFIRMED");
    assert.deepEqual(repeated, first, "the untrusted terminal result remains stable");
    assert.equal(executeCalls, 0, "an expired ambiguous provider call is never submitted again");
    assert.equal(deleteCalls, 1, "the exact runtime is cleaned before the uncertain result is finalized");
    assert.equal((await readGoogleColabOperation(db, owner, runId, planFingerprint)).state, "terminal");
  } finally {
    close();
  }
});
