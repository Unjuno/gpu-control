import assert from "node:assert/strict";
import test from "node:test";
import { submitRunpodExperiment } from "./runpod_submission.js";
import { synchronizeRunpodExperiment } from "./runpod_lifecycle.js";
import { validRunpodApprovedPlan } from "./runpod_plan.js";
import { prepareRunpodExperiment, RUNPOD_REPOSITORY, RUNPOD_WORKLOAD } from "./runpod_plan.js";
import { cancelLocalRun } from "./local_run_cancellation.js";
import { reserveProviderBudget } from "./provider_budget_policy.js";
import { createMigratedSitesDatabase } from "../test-support/migrated_sites_database.js";
import { PROVIDER_ROUTES } from "./provider_catalog.js";

const ENDPOINT_ID = PROVIDER_ROUTES.runpod_gpu.endpoint_id;

const SOURCE = "1".repeat(40);
const IMAGE = `ghcr.io/unjuno/gpu-control-runpod-canary@sha256:${"a".repeat(64)}`;
const KEY = Buffer.from(Array.from({ length: 32 }, (_, i) => i)).toString("base64");

function lifecycleDatabase(DB) {
  return { ...DB, failNextLeaseTransition: false, failLeaseTransitionTo: null, async batch(statements) {
    const leaseTransition = statements.find((statement) =>
      statement.sql.includes("UPDATE provider_account_leases SET state=?"));
    if (leaseTransition && (this.failNextLeaseTransition ||
        this.failLeaseTransitionTo === leaseTransition.values[0])) {
      this.failNextLeaseTransition = false;
      this.failLeaseTransitionTo = null;
      throw new Error("injected account lease transition failure");
    }
    return DB.batch(statements);
  } };
}

function environment() {
  const { sqlite: raw, DB } = createMigratedSitesDatabase();
  return { raw, env: { DB: lifecycleDatabase(DB), RUNPOD_API_KEY: "rpa_test_abcdefghijklmnopqrstuvwxyz",
    RUNPOD_WORKLOAD_IMAGE: IMAGE, RUNPOD_GPU_ID: "NVIDIA RTX 2000 Ada Generation",
    RUNPOD_SERVERLESS_HOURLY_PRICE_USD: "0.240000",
    RUNPOD_SERVERLESS_GPU_POOL_ID: "ADA_24",
    RUNPOD_WORKLOAD_SOURCE_SHA: SOURCE, RUNPOD_WORKLOAD_ADMISSION_ENABLED: "true",
    RUNPOD_LIVE_COMPLETION_TRANSPORT_VERIFIED: "true",
    RUNPOD_STATE_KEY_B64: KEY, RUNPOD_ACCOUNT_SCOPE_ID: "primary",
    RUNPOD_ACCOUNT_SCOPE_HMAC_KEY_B64: KEY } };
}

test("Runpod submit fails closed when live completion transport is not verified", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-unverified-transport" }, { client, now: 100 });
    env.RUNPOD_LIVE_COMPLETION_TRANSPORT_VERIFIED = "false";
    const result = await submitRunpodExperiment(env, "site-owner", {
      run_id: prepared.run_id, plan_fingerprint: prepared.plan_fingerprint,
      provider_approved_plan: prepared.provider_approved_plan,
    }, { client, now: 101, reserveBudget: async () => true });
    assert.equal(result.status, "blocked");
    assert.equal(result.blocking_reason, "RUNPOD_LIVE_COMPLETION_TRANSPORT_UNVERIFIED");
    assert.equal(client.creates, 0);
    assert.equal(raw.prepare("SELECT COUNT(*) AS count FROM runs").get().count, 0);
  } finally { raw.close(); }
});

test("RunPod cancellation winning after budget reservation stops submit and releases the reservation", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-cancel-before-submit" }, { client, now: 100 });
    const result = await submitRunpodExperiment(env, "site-owner", {
      run_id: prepared.run_id, plan_fingerprint: prepared.plan_fingerprint,
      provider_approved_plan: prepared.provider_approved_plan,
    }, { client, now: 101, reserveBudget: async (reservation) => {
      const reserved = await reserveProviderBudget(env, reservation);
      const cancelled = await cancelLocalRun(env, "site-owner", prepared.run_id,
        { synchronizeRunpod: synchronizeRunpodExperiment });
      assert.equal(cancelled.status, "ok");
      assert.equal(raw.prepare("SELECT COUNT(*) AS count FROM provider_budget_reservations WHERE run_id=?")
        .get(prepared.run_id).count, 0, "cancellation itself releases the reservation before submit resumes");
      return reserved;
    } });

    assert.equal(result.status, "blocked");
    assert.equal(result.blocking_reason, "RUN_CANCELLED_BEFORE_PROVIDER_SUBMISSION");
    assert.equal(result.machine_state.job_submitted, false);
    assert.equal(client.creates, 0);
    assert.equal(raw.prepare("SELECT state FROM runs WHERE id=?").get(prepared.run_id).state, "cancelled");
    assert.equal(raw.prepare("SELECT state FROM plans WHERE id=?").get(prepared.run_id).state, "expired");
    const receipt = JSON.parse(raw.prepare("SELECT cleanup_receipt_json FROM runs WHERE id=?").get(prepared.run_id).cleanup_receipt_json);
    assert.equal(receipt.termination, "not_submitted");
    assert.equal(raw.prepare("SELECT COUNT(*) AS count FROM provider_budget_reservations WHERE run_id=?")
      .get(prepared.run_id).count, 0);
    assert.equal(raw.prepare("SELECT COUNT(*) AS count FROM provider_account_leases WHERE run_id=?")
      .get(prepared.run_id).count, 0);
  } finally { raw.close(); }
});

test("RunPod cancellation of a queued D1 run wins before account lease or provider submission", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-cancel-queued" }, { client, now: 100 });
    const originalBatch = env.DB.batch.bind(env.DB);
    let cancelled = false;
    env.DB.batch = async (statements) => {
      const result = await originalBatch(statements);
      if (!cancelled && statements.some((statement) => statement.sql.includes("INSERT INTO human_authorizations"))) {
        cancelled = true;
        const response = await cancelLocalRun(env, "site-owner", prepared.run_id,
          { synchronizeRunpod: synchronizeRunpodExperiment });
        assert.equal(response.status, "ok");
        assert.equal(response.machine_state.state, "cancelled");
        assert.equal(raw.prepare("SELECT COUNT(*) AS count FROM provider_budget_reservations WHERE run_id=?")
          .get(prepared.run_id).count, 0, "queued cancellation releases reservation atomically");
      }
      return result;
    };
    const result = await submitRunpodExperiment(env, "site-owner", {
      run_id: prepared.run_id, plan_fingerprint: prepared.plan_fingerprint,
      provider_approved_plan: prepared.provider_approved_plan,
    }, { client, now: 101, reserveBudget: async (reservation) => reserveProviderBudget(env, reservation) });

    assert.equal(result.status, "blocked");
    assert.equal(client.creates, 0);
    assert.equal(raw.prepare("SELECT state FROM runs WHERE id=?").get(prepared.run_id).state, "cancelled");
    assert.equal(raw.prepare("SELECT state FROM plans WHERE id=?").get(prepared.run_id).state, "expired");
    assert.equal(raw.prepare("SELECT COUNT(*) AS count FROM provider_budget_reservations WHERE run_id=?")
      .get(prepared.run_id).count, 0);
    assert.equal(raw.prepare("SELECT COUNT(*) AS count FROM provider_account_leases WHERE run_id=?")
      .get(prepared.run_id).count, 0);
  } finally { raw.close(); }
});

test("repeating cancellation repairs an older leaked reservation on a confirmed RunPod tombstone", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-replay-cancelled-tombstone" }, { client, now: 100 });
    await cancelLocalRun(env, "site-owner", prepared.run_id, { synchronizeRunpod: synchronizeRunpodExperiment });
    raw.prepare(`INSERT INTO provider_budget_reservations
      (run_id, provider, period_key, reserved_microusd, created_at) VALUES (?, 'runpod_gpu', '2026-12', 100000, 101)`)
      .run(prepared.run_id);

    const repeated = await cancelLocalRun(env, "site-owner", prepared.run_id,
      { synchronizeRunpod: synchronizeRunpodExperiment });

    assert.equal(repeated.status, "ok");
    assert.equal(raw.prepare("SELECT COUNT(*) AS count FROM provider_budget_reservations WHERE run_id=?")
      .get(prepared.run_id).count, 0);
  } finally { raw.close(); }
});

test("RunPod cancellation recorded during pre-submit checks prevents the provider create call", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-cancel-during-precreate" }, { client, now: 100 });
    const originalOffer = client.getVerifiedOffer.bind(client);
    let cancelResponse = null;
    client.getVerifiedOffer = async () => {
      cancelResponse = await cancelLocalRun(env, "site-owner", prepared.run_id,
        { synchronizeRunpod: synchronizeRunpodExperiment });
      return originalOffer();
    };
    const result = await submitRunpodExperiment(env, "site-owner", {
      run_id: prepared.run_id, plan_fingerprint: prepared.plan_fingerprint,
      provider_approved_plan: prepared.provider_approved_plan,
    }, { client, now: 101, reserveBudget: async (reservation) => reserveProviderBudget(env, reservation) });

    assert.equal(cancelResponse.status, "pending", "the cancellation intent is durable while pre-submit checks finish");
    assert.equal(result.status, "blocked");
    assert.equal(result.blocking_reason, "RUN_CANCELLED_BEFORE_PROVIDER_SUBMISSION");
    assert.equal(client.creates, 0);
    const run = raw.prepare("SELECT state, cancel_requested, cleanup_state, failure_code FROM runs WHERE id=?")
      .get(prepared.run_id);
    assert.equal(run.state, "cancelled");
    assert.equal(run.cancel_requested, 1);
    assert.equal(run.cleanup_state, "confirmed");
    assert.equal(run.failure_code, "CALLER_CANCELLED");
    assert.equal(raw.prepare("SELECT state FROM provider_account_leases WHERE run_id=?").get(prepared.run_id).state, "released");
    assert.equal(raw.prepare("SELECT COUNT(*) AS count FROM provider_budget_reservations WHERE run_id=?")
      .get(prepared.run_id).count, 0);
  } finally { raw.close(); }
});

test("status releases a reserved RunPod account lease after interruption following queued cancellation", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-cancel-lease-recovery" }, { client, now: 100 });
    const originalBatch = env.DB.batch.bind(env.DB);
    let cancelled = false;
    env.DB.batch = async (statements) => {
      const result = await originalBatch(statements);
      if (!cancelled && statements.some((statement) => statement.sql.includes("INSERT INTO provider_account_leases"))) {
        cancelled = true;
        const response = await cancelLocalRun(env, "site-owner", prepared.run_id,
          { synchronizeRunpod: synchronizeRunpodExperiment });
        assert.equal(response.status, "ok");
        throw new Error("injected interruption after queued cancellation");
      }
      return result;
    };
    const submitted = await submitRunpodExperiment(env, "site-owner", {
      run_id: prepared.run_id, plan_fingerprint: prepared.plan_fingerprint,
      provider_approved_plan: prepared.provider_approved_plan,
    }, { client, now: 101, reserveBudget: async (reservation) => reserveProviderBudget(env, reservation) });
    assert.equal(submitted.status, "blocked");
    assert.equal(raw.prepare("SELECT state FROM provider_account_leases WHERE run_id=?").get(prepared.run_id).state, "reserved");

    const recovered = await synchronizeRunpodExperiment(env, "site-owner", prepared.run_id, { client, now: 102 });
    assert.equal(recovered.state, "cancelled");
    assert.equal(recovered.cleanup_state, "confirmed");
    assert.equal(raw.prepare("SELECT state FROM provider_account_leases WHERE run_id=?").get(prepared.run_id).state, "released");
    assert.equal(client.creates, 0);
  } finally { raw.close(); }
});

class FakeRunpod {
  constructor() { this.creates = 0; this.terminated = 0; this.jobId = "job-test-123"; }
  async getVerifiedOffer() { return { gpuId: "NVIDIA RTX 2000 Ada Generation", cloud: "SERVERLESS", gpuCount: 1,
    hourlyPriceUsd: 0.24, availability: "CONFIGURED", dataCenterId: ENDPOINT_ID, checkedAt: 100,
    validForSeconds: 300, source: "runpod-serverless-endpoint-config" }; }
  async submitJob() { this.creates += 1; return { id: this.jobId, status: "IN_QUEUE" }; }
  async getJob() { return { id: this.jobId, status: "IN_PROGRESS" }; }
  async cancelJob() { this.terminated += 1; return { id: this.jobId, status: "CANCELLED" }; }
  async getSubmissionReceipt() { return null; }
}

test("provider-reported RunPod failure writes terminal evidence before releasing its lease", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  client.getJob = async () => ({ id: client.jobId, status: "FAILED" });
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-terminal-failure" }, { client, now: 100 });
    const args = { run_id: prepared.run_id, plan_fingerprint: prepared.plan_fingerprint,
      provider_approved_plan: prepared.provider_approved_plan };
    await submitRunpodExperiment(env, "site-owner", args,
      { client, now: 101, reserveBudget: async () => true });

    const terminal = await synchronizeRunpodExperiment(env, "site-owner", prepared.run_id, { client, now: 102 });
    assert.equal(terminal.state, "failed");
    assert.equal(terminal.failure_code, "RUNPOD_FAILED");
    assert.equal(terminal.cleanup_state, "confirmed");
    assert.equal(JSON.parse(terminal.cleanup_receipt_json).provider_status, "FAILED");
    assert.equal(raw.prepare("SELECT state FROM provider_account_leases WHERE run_id=?")
      .get(prepared.run_id).state, "released");
    assert.equal(client.creates, 1);
    assert.equal(client.terminated, 0, "provider terminal observation must not issue another cancel");
  } finally { raw.close(); }
});

test("mismatched RunPod job identity does not terminalize the run or release its lease", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  client.getJob = async () => ({ id: "job-for-another-run", status: "FAILED" });
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-terminal-job-mismatch" }, { client, now: 100 });
    const args = { run_id: prepared.run_id, plan_fingerprint: prepared.plan_fingerprint,
      provider_approved_plan: prepared.provider_approved_plan };
    await submitRunpodExperiment(env, "site-owner", args,
      { client, now: 101, reserveBudget: async () => true });

    await assert.rejects(synchronizeRunpodExperiment(env, "site-owner", prepared.run_id, { client, now: 102 }),
      (error) => error.code === "RUNPOD_INVALID_JOB_STATUS");
    const run = raw.prepare("SELECT state, provider_phase, cleanup_state FROM runs WHERE id=?")
      .get(prepared.run_id);
    assert.equal(run.state, "running");
    assert.equal(run.provider_phase, "provisioning");
    assert.equal(run.cleanup_state, "pending");
    assert.equal(raw.prepare("SELECT state FROM provider_account_leases WHERE run_id=?")
      .get(prepared.run_id).state, "active");
    assert.equal(client.creates, 1, "status mismatch must not allocate a replacement job");
    assert.equal(client.terminated, 0);
  } finally { raw.close(); }
});

test("missing RunPod account lease fails closed without querying or reallocating", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  let providerReads = 0;
  client.getJob = async () => { providerReads += 1; return { id: client.jobId, status: "IN_PROGRESS" }; };
  client.getSubmissionReceipt = async () => { providerReads += 1; return null; };
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-missing-account-lease" }, { client, now: 100 });
    const args = { run_id: prepared.run_id, plan_fingerprint: prepared.plan_fingerprint,
      provider_approved_plan: prepared.provider_approved_plan };
    await submitRunpodExperiment(env, "site-owner", args,
      { client, now: 101, reserveBudget: async () => true });
    assert.equal(client.creates, 1);
    assert.equal(raw.prepare("SELECT provider_job_id, state, cleanup_state FROM runs WHERE id=?")
      .get(prepared.run_id).provider_job_id, client.jobId);

    raw.exec("PRAGMA foreign_keys=OFF");
    raw.prepare("DELETE FROM provider_account_leases WHERE provider='runpod' AND run_id=?")
      .run(prepared.run_id);
    await assert.rejects(synchronizeRunpodExperiment(env, "site-owner", prepared.run_id, { client, now: 102 }),
      (error) => error.message === "RUNPOD_ACCOUNT_LEASE_MISSING");

    const run = raw.prepare("SELECT provider_job_id, state, provider_phase, cleanup_state FROM runs WHERE id=?")
      .get(prepared.run_id);
    assert.equal(run.provider_job_id, client.jobId);
    assert.equal(run.state, "running");
    assert.equal(run.provider_phase, "provisioning");
    assert.equal(run.cleanup_state, "pending");
    assert.equal(client.creates, 1, "missing journal state cannot allocate a replacement job");
    assert.equal(providerReads, 0, "provider reads require the missing account-scope fence");
    assert.equal(client.terminated, 0, "missing journal state cannot claim cleanup");
  } finally { raw.close(); }
});

test("an ambiguous relay response recovers the one claimed provider job without resubmitting", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  let receiptReady = false;
  client.submitJob = async () => { client.creates += 1; throw new Error("lost response"); };
  client.getSubmissionReceipt = async () => receiptReady ? { id: client.jobId, status: "IN_QUEUE" } : null;
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-receipt-recovery" }, { client, now: 100 });
    const args = { run_id: prepared.run_id, plan_fingerprint: prepared.plan_fingerprint,
      provider_approved_plan: prepared.provider_approved_plan };
    await submitRunpodExperiment(env, "site-owner", args, { client, now: 101, reserveBudget: async () => true });
    raw.prepare("UPDATE runs SET cancel_requested=1 WHERE id=?").run(prepared.run_id);
    receiptReady = true;
    const recovered = await synchronizeRunpodExperiment(env, "site-owner", prepared.run_id, { client, now: 102 });
    assert.equal(recovered.provider_job_id, client.jobId);
    assert.equal(recovered.state, "cancelled");
    assert.equal(recovered.provider_phase, "terminal");
    assert.equal(recovered.cleanup_state, "confirmed");
    assert.equal(client.creates, 1);
    assert.equal(client.terminated, 1);
    assert.equal(raw.prepare("SELECT state FROM provider_account_leases").get().state, "released");
  } finally { raw.close(); }
});

test("Runpod submit is idempotent and cancellation confirms cleanup before releasing the account", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-test-one" }, { client, now: 100 });
    assert.equal(validRunpodApprovedPlan(prepared.provider_approved_plan), true);
    const args = { run_id: prepared.run_id, plan_fingerprint: prepared.plan_fingerprint,
      provider_approved_plan: prepared.provider_approved_plan };
    const first = await submitRunpodExperiment(env, "site-owner", args,
      { client, now: 101, reserveBudget: async () => true });
    assert.equal(first.status, "pending"); assert.equal(client.creates, 1);
    const replay = await submitRunpodExperiment(env, "site-owner", args,
      { client, now: 102, reserveBudget: async () => true });
    assert.equal(replay.status, "pending"); assert.equal(client.creates, 1);
    const cancelled = await synchronizeRunpodExperiment(env, "site-owner", prepared.run_id, { client, cancel: true });
    assert.equal(cancelled.state, "cancelled"); assert.equal(cancelled.cleanup_state, "confirmed");
    assert.equal(client.terminated, 1);
    assert.equal(raw.prepare("SELECT state FROM provider_account_leases").get().state, "released");
    raw.prepare(`INSERT INTO provider_budget_reservations
      (run_id, provider, period_key, reserved_microusd, created_at) VALUES (?, 'runpod_gpu', '2026-12', 100000, 103)`)
      .run(prepared.run_id);
    const repeatedCancel = await cancelLocalRun(env, "site-owner", prepared.run_id,
      { synchronizeRunpod: synchronizeRunpodExperiment });
    assert.equal(repeatedCancel.machine_state.provider_resource_created, true);
    assert.equal(repeatedCancel.machine_state.cancellation_requested, true);
    assert.equal(repeatedCancel.machine_state.cleanup_state, "confirmed");
    assert.equal(raw.prepare("SELECT COUNT(*) AS count FROM provider_budget_reservations WHERE run_id=?")
      .get(prepared.run_id).count, 0);
  } finally { raw.close(); }
});

test("a cleaned terminal RunPod run stays readable after a later run reuses the account lease", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  try {
    const first = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-history-first" }, { client, now: 100 });
    const firstArgs = { run_id: first.run_id, plan_fingerprint: first.plan_fingerprint,
      provider_approved_plan: first.provider_approved_plan };
    await submitRunpodExperiment(env, "site-owner", firstArgs,
      { client, now: 101, reserveBudget: async () => true });
    const terminal = await synchronizeRunpodExperiment(env, "site-owner", first.run_id,
      { client, cancel: true });
    assert.equal(terminal.state, "cancelled");
    assert.equal(terminal.cleanup_state, "confirmed");
    assert.ok(terminal.cleanup_receipt_json);

    const second = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-history-second" }, { client, now: 100 });
    await submitRunpodExperiment(env, "site-owner", { run_id: second.run_id,
      plan_fingerprint: second.plan_fingerprint, provider_approved_plan: second.provider_approved_plan },
    { client, now: 101, reserveBudget: async () => true });

    const priorRead = await synchronizeRunpodExperiment(env, "site-owner", first.run_id, { client });
    assert.equal(priorRead.id, first.run_id);
    assert.equal(priorRead.state, "cancelled");
    assert.equal(priorRead.cleanup_state, "confirmed");
    assert.equal(raw.prepare("SELECT run_id FROM provider_account_leases").get().run_id, second.run_id,
      "reading a terminal historical run must not change the current account lease");
    assert.equal(client.creates, 2);
  } finally { raw.close(); }
});

test("Runpod submit does not depend on a chat-driven cleanup heartbeat", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-stale-heartbeat" }, { client, now: 100 });
    const result = await submitRunpodExperiment(env, "site-owner", {
      run_id: prepared.run_id, plan_fingerprint: prepared.plan_fingerprint,
      provider_approved_plan: prepared.provider_approved_plan,
    }, { client, now: 101, reserveBudget: async () => true });
    assert.equal(result.status, "pending");
    assert.equal(client.creates, 1);
  } finally { raw.close(); }
});

test("an ambiguous Serverless submit is never retried and releases after provider TTL", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  client.submitJob = async () => { client.creates += 1; throw new Error("lost response"); };
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-ambiguous-submit" }, { client, now: 100 });
    const args = { run_id: prepared.run_id, plan_fingerprint: prepared.plan_fingerprint,
      provider_approved_plan: prepared.provider_approved_plan };
    const submitted = await submitRunpodExperiment(env, "site-owner", args,
      { client, now: 101, reserveBudget: async () => true });
    assert.equal(submitted.machine_state.provider_phase, "uncertain");
    assert.equal(client.creates, 1);
    const reconciled = await synchronizeRunpodExperiment(env, "site-owner", prepared.run_id, { client });
    assert.equal(reconciled.state, "failed");
    assert.equal(reconciled.failure_code, "RUNPOD_AMBIGUOUS_SUBMIT_TTL_ELAPSED");
    assert.equal(client.creates, 1);
    assert.equal(raw.prepare("SELECT state FROM provider_account_leases").get().state, "released");
  } finally { raw.close(); }
});

test("an unavailable relay receipt cannot strand an ambiguous run after provider TTL", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  client.submitJob = async () => { client.creates += 1; throw new Error("lost response"); };
  client.getSubmissionReceipt = async () => { throw new Error("receipt unavailable"); };
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-receipt-unavailable" }, { client, now: 100 });
    const submitted = await submitRunpodExperiment(env, "site-owner", {
      run_id: prepared.run_id, plan_fingerprint: prepared.plan_fingerprint,
      provider_approved_plan: prepared.provider_approved_plan,
    }, { client, now: 101, reserveBudget: async () => true });
    assert.equal(submitted.machine_state.provider_phase, "uncertain");
    const reconciled = await synchronizeRunpodExperiment(env, "site-owner", prepared.run_id, { client });
    assert.equal(reconciled.state, "failed");
    assert.equal(reconciled.failure_code, "RUNPOD_AMBIGUOUS_SUBMIT_TTL_ELAPSED");
    assert.equal(client.creates, 1);
    assert.equal(raw.prepare("SELECT state FROM provider_account_leases").get().state, "released");
  } finally { raw.close(); }
});

test("terminal TTL evidence resumes an uncertain account lease after a partial cleanup write", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  client.submitJob = async () => { client.creates += 1; throw new Error("lost response"); };
  client.getJob = async () => { throw new Error("terminal recovery must not query the provider"); };
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-ttl-cleanup-resume" }, { client, now: 100 });
    await submitRunpodExperiment(env, "site-owner", { run_id: prepared.run_id,
      plan_fingerprint: prepared.plan_fingerprint, provider_approved_plan: prepared.provider_approved_plan },
    { client, now: 101, reserveBudget: async () => true });

    env.DB.failNextLeaseTransition = true;
    await assert.rejects(synchronizeRunpodExperiment(env, "site-owner", prepared.run_id,
      { client, now: 402 }), /injected account lease transition failure/);
    const partial = raw.prepare(`SELECT state, cleanup_state, cleanup_receipt_json FROM runs WHERE id=?`)
      .get(prepared.run_id);
    assert.equal(partial.state, "failed");
    assert.equal(partial.cleanup_state, "confirmed");
    assert.equal(JSON.parse(partial.cleanup_receipt_json).termination, "job_ttl_elapsed_after_ambiguous_submit");
    assert.equal(raw.prepare("SELECT state FROM provider_account_leases").get().state, "uncertain");

    const recovered = await synchronizeRunpodExperiment(env, "site-owner", prepared.run_id, { client, now: 403 });
    assert.equal(recovered.state, "failed");
    assert.equal(recovered.cleanup_state, "confirmed");
    assert.equal(raw.prepare("SELECT state FROM provider_account_leases").get().state, "released");
    assert.equal(client.creates, 1, "recovery must not allocate another job");

    const replayed = await synchronizeRunpodExperiment(env, "site-owner", prepared.run_id, { client, now: 404 });
    assert.equal(replayed.state, "failed");
    assert.equal(replayed.cleanup_state, "confirmed");
    assert.equal(raw.prepare("SELECT state FROM provider_account_leases").get().state, "released");
    assert.equal(client.creates, 1, "repeated status must not allocate another job");
  } finally { raw.close(); }
});

test("terminal TTL evidence resumes when the cleanup-pending sentinel was persisted", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  client.submitJob = async () => { client.creates += 1; throw new Error("lost response"); };
  client.getJob = async () => { throw new Error("terminal recovery must not query the provider"); };
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-ttl-persisted-sentinel" }, { client, now: 100 });
    await submitRunpodExperiment(env, "site-owner", { run_id: prepared.run_id,
      plan_fingerprint: prepared.plan_fingerprint, provider_approved_plan: prepared.provider_approved_plan },
    { client, now: 101, reserveBudget: async () => true });

    env.DB.failLeaseTransitionTo = "released";
    await assert.rejects(synchronizeRunpodExperiment(env, "site-owner", prepared.run_id,
      { client, now: 402 }), /injected account lease transition failure/);
    const partial = raw.prepare(`SELECT state, provider_job_id FROM provider_account_leases`).get();
    assert.equal(partial.state, "cleanup_pending");
    assert.equal(partial.provider_job_id, `unknown-${prepared.run_id}`);

    const recovered = await synchronizeRunpodExperiment(env, "site-owner", prepared.run_id, { client, now: 403 });
    assert.equal(recovered.state, "failed");
    assert.equal(recovered.cleanup_state, "confirmed");
    assert.equal(raw.prepare("SELECT state FROM provider_account_leases").get().state, "released");
    assert.equal(client.creates, 1, "recovery must not allocate another job");

    const replayed = await synchronizeRunpodExperiment(env, "site-owner", prepared.run_id, { client, now: 404 });
    assert.equal(replayed.state, "failed");
    assert.equal(replayed.cleanup_state, "confirmed");
    assert.equal(raw.prepare("SELECT state FROM provider_account_leases").get().state, "released");
    assert.equal(client.creates, 1, "repeated status must not allocate another job");
  } finally { raw.close(); }
});

test("confirmed cancellation resumes an active account lease without repeating cancellation", async () => {
  const { raw, env } = environment(); const client = new FakeRunpod();
  try {
    const prepared = await prepareRunpodExperiment(env, "site-owner", { repository: RUNPOD_REPOSITORY,
      commit: SOURCE, workload: RUNPOD_WORKLOAD, parameters: {}, runtime_seconds: 30,
      max_cost_usd: "1.00", idempotency_key: "runpod-cancel-cleanup-resume" }, { client, now: 100 });
    await submitRunpodExperiment(env, "site-owner", { run_id: prepared.run_id,
      plan_fingerprint: prepared.plan_fingerprint, provider_approved_plan: prepared.provider_approved_plan },
    { client, now: 101, reserveBudget: async () => true });

    env.DB.failNextLeaseTransition = true;
    await assert.rejects(synchronizeRunpodExperiment(env, "site-owner", prepared.run_id,
      { client, cancel: true, now: 102 }), /injected account lease transition failure/);
    assert.equal(raw.prepare("SELECT state, cleanup_state FROM runs WHERE id=?").get(prepared.run_id).cleanup_state,
      "confirmed");
    assert.equal(raw.prepare("SELECT state FROM provider_account_leases").get().state, "active");
    assert.equal(client.terminated, 1);

    client.cancelJob = async () => { throw new Error("confirmed terminal cleanup must not cancel again"); };
    const recovered = await synchronizeRunpodExperiment(env, "site-owner", prepared.run_id, { client, now: 103 });
    assert.equal(recovered.state, "cancelled");
    assert.equal(raw.prepare("SELECT state FROM provider_account_leases").get().state, "released");
    assert.equal(client.terminated, 1);
  } finally { raw.close(); }
});
