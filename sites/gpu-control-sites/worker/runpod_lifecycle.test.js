import assert from "node:assert/strict";
import test from "node:test";
import { submitRunpodExperiment } from "./runpod_submission.js";
import { synchronizeRunpodExperiment } from "./runpod_lifecycle.js";
import { validRunpodApprovedPlan, prepareRunpodExperiment, RUNPOD_REPOSITORY, RUNPOD_WORKLOAD } from "./runpod_plan.js";
import { cancelLocalRun } from "./local_run_cancellation.js";
import { reserveProviderBudget } from "./provider_budget_policy.js";
import { environment, FakeRunpod, SOURCE } from "../test-support/runpod_lifecycle_test_fixture.js";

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
