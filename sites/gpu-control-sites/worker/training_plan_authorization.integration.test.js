import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import test from "node:test";
import worker from "./index.js";
import { submitTrainingPlan } from "./training_submit.js";
import { handleTrainingTool } from "./training_tools.js";
import { persistTrainingTerminalResult } from "./training_provider_observations.js";
import { claimTrainingDispatch } from "./training_dispatch_claim.js";
import { confirmTrainingChallenge, issueTrainingChallenge } from "./training_authorization.js";
import { getOwnedTrainingSource } from "./training_source.js";
import { canonicalJson } from "./canonical_json.js";
import { createTrainingRegistrationFixture } from "../test-support/training_registration_fixture.js";
import { configureProviderAdapterTestEnvironment } from "../test-support/worker_integration_fixtures.js";

const siteOrigin = "https://gpu-control-sites.unjuno.chatgpt.site";

function modalAccountEvidence({ gpu, usageLimitUsd, hourlyPriceUsd, creditsUsedUsd = "0.15",
  chargesUsd = "0.00", verifiedAt = Math.floor(Date.now() / 1000), expiresAt = verifiedAt + 1800 }) {
  const body = { schema_version: 1, workspace: "unjuno", environment: "main",
    usage_limit_usd: usageLimitUsd, credits_used_usd: creditsUsedUsd, charges_usd: chargesUsd,
    gpu, hourly_price_usd: hourlyPriceUsd, price_source: "https://modal.com/pricing",
    verified_at: verifiedAt, expires_at: expiresAt };
  return { ...body, evidence_id: createHash("sha256").update(canonicalJson(body)).digest("hex") };
}

test("MAP training plans preserve owner, budget, authorization, and cleanup invariants", async () => {
  const { db, env, call, close, sourceSha, imageDigest } = createTrainingRegistrationFixture();
  try {
    const args = { repository: "Unjuno/model-as-a-paper", commit: sourceSha };
    const first = await call("test-owner", "training_register", args);
    const configured = { ...args, dataset: "papers", run_name: "map44m-first", steps: 100 };
    const spec = await call("test-owner", "training_register", configured);
    env.GPU_CONTROL_ALLOWED_USER_IDS = "test-owner";
    assert.equal((await call("other-owner", "training_list", {})).error, "SITE_USER_NOT_AUTHORIZED");
    const own = (await call("test-owner", "training_list", {})).machine_state.registrations;
    assert.equal(own.length, 1);
    assert.equal(own[0].execution_profile_configured, false);
    assert.equal(own[0].state, "registered");
    assert.equal(own[0].can_prepare, false);
    assert.equal(own[0].registration_id, first.machine_state.registration_id);
    const specPreview = { registration_id: first.machine_state.registration_id,
      execution_spec_id: spec.machine_state.execution_spec_id, runtime_seconds: 120, max_cost_microusd: 100000 };
    assert.equal((await call("test-owner", "training_preview",
      { ...specPreview, max_cost_microusd: 250001 })).error, "INVALID_ARGUMENTS");
    const previewSpec = await call("test-owner", "training_preview", specPreview);
    assert.equal(previewSpec.blocking_reason, "TRAINING_PROFILE_UNAVAILABLE");
    assert.equal(previewSpec.machine_state.dataset, "papers");
    assert.equal(previewSpec.machine_state.steps, 100);
    const prepareSpec = await call("test-owner", "training_prepare",
      { ...specPreview, idempotency_key: "map-training-no-profile" });
    assert.equal(prepareSpec.status, "blocked");
    assert.equal(prepareSpec.blocking_reason, "TRAINING_PROFILE_UNAVAILABLE");
    assert.ok(!prepareSpec.next_allowed_actions.includes("training_submit"));
    assert.equal(db.prepare("SELECT COUNT(*) AS count FROM training_plans WHERE owner_id=?")
      .get("test-owner").count, 0);
    env.MAP_TRAINING_SOURCE_SHA = sourceSha;
    env.MAP_TRAINING_IMAGE_DIGEST = imageDigest;
    env.MAP_TRAINING_HOURLY_MICROUSD = "400000";
    env.MAP_TRAINING_QUOTE_EXPIRES_AT = String(Math.floor(Date.now() / 1000) + 600);
    env.MAP_TRAINING_MONTHLY_MICROUSD = "1000000";
    env.MAP_TRAINING_ACCOUNT_EVIDENCE_JSON = JSON.stringify(modalAccountEvidence({
      gpu: "L4", usageLimitUsd: "1.00", hourlyPriceUsd: "0.400000",
    }));
    env.GPU_CONTROL_ALLOWED_USER_IDS = "minimal-owner";
    const repoOnly = await call("minimal-owner", "training_register", { repository: "https://github.com/Unjuno/model-as-a-paper" });
    assert.equal(repoOnly.machine_state.commit, sourceSha);
    assert.match(repoOnly.machine_state.registration_id, /^[0-9a-f]{32}$/);
    env.GPU_CONTROL_ALLOWED_USER_IDS = "test-owner";
    const readyPreview = await call("test-owner", "training_preview", specPreview);
    assert.equal(readyPreview.status, "ok");
    assert.equal(readyPreview.machine_state.image_digest, env.MAP_TRAINING_IMAGE_DIGEST);
    env.GPU_CONTROL_ALLOWED_USER_IDS = "minimal-owner";
    const minimalPreview = await call("minimal-owner", "training_preview", { registration_id: repoOnly.machine_state.registration_id });
    assert.equal(minimalPreview.status, "ok");
    assert.equal(minimalPreview.machine_state.runtime_seconds, 120);
    assert.equal(minimalPreview.machine_state.max_cost_microusd, 250000);
    const minimalPrepare = await call("minimal-owner", "training_prepare", { registration_id: repoOnly.machine_state.registration_id });
    assert.equal(minimalPrepare.status, "ok");
    assert.match(minimalPrepare.machine_state.idempotency_key, /^map-[0-9a-f]{32}$/);
    assert.equal((await call("minimal-owner", "training_cancel", { run_id: minimalPrepare.machine_state.run_id })).machine_state.state, "cancelled");
    env.GPU_CONTROL_ALLOWED_USER_IDS = "test-owner";
    const savedPlan = await call("test-owner", "training_prepare",
      { ...specPreview, idempotency_key: "map-prepared-without-admission" });
    assert.equal(savedPlan.status, "ok");
    assert.equal(savedPlan.approved_plan.dataset, "papers");
    assert.equal(savedPlan.approved_plan.run_name, "map44m-first");
    assert.equal(savedPlan.approved_plan.steps, 100);
    assert.equal(savedPlan.machine_state.executable, false);
    assert.ok(!savedPlan.next_allowed_actions.includes("training_submit"));
    assert.equal(savedPlan.machine_state.authorization_state, "unavailable");
    assert.equal(savedPlan.machine_state.authorization_url, undefined);
    const disabledStatus = await call("test-owner", "training_status", { run_id: savedPlan.machine_state.run_id });
    assert.equal(disabledStatus.machine_state.authorization_state, "unavailable");
    assert.equal(disabledStatus.machine_state.authorization_url, undefined);
    env.MAP_TRAINING_ADMISSION_ENABLED = "true";
    const attempted = await call("test-owner", "training_submit", { run_id: savedPlan.machine_state.run_id,
      plan_fingerprint: savedPlan.machine_state.plan_fingerprint, approved_plan: savedPlan.approved_plan });
    assert.equal(attempted.blocking_reason, "TRAINING_ADMISSION_DISABLED");
    delete env.MAP_TRAINING_ADMISSION_ENABLED;
    delete env.MAP_TRAINING_SOURCE_SHA;
    delete env.MAP_TRAINING_IMAGE_DIGEST;
    delete env.MAP_TRAINING_HOURLY_MICROUSD;
    delete env.MAP_TRAINING_QUOTE_EXPIRES_AT;
    assert.equal((await call("other-owner", "training_preview", specPreview)).error,
      "SITE_USER_NOT_AUTHORIZED");
    const otherSource = await call("test-owner", "training_register", { ...args, commit: "f".repeat(40) });
    assert.equal((await call("test-owner", "training_preview",
      { ...specPreview, registration_id: otherSource.machine_state.registration_id })).error,
      "TRAINING_REGISTRATION_NOT_FOUND");
    const registrationId = own[0].registration_id;
    assert.deepEqual({ ...await getOwnedTrainingSource(env.DB, "test-owner", registrationId) }, {
      registration_id: registrationId, repository: "unjuno/model-as-a-paper", commit: sourceSha,
    });
    await assert.rejects(getOwnedTrainingSource(env.DB, "other-owner", registrationId),
      { message: "TRAINING_REGISTRATION_NOT_FOUND" });
    const preview = { registration_id: registrationId, execution_spec_id: spec.machine_state.execution_spec_id,
      runtime_seconds: 120,
      max_cost_microusd: 100000 };
    assert.equal((await call("other-owner", "training_preview", preview)).error,
      "SITE_USER_NOT_AUTHORIZED");
    assert.equal((await call("test-owner", "training_preview", preview)).blocking_reason,
      "TRAINING_PROFILE_UNAVAILABLE");
    env.MAP_TRAINING_SOURCE_SHA = "c".repeat(40);
    env.MAP_TRAINING_IMAGE_DIGEST = imageDigest;
    assert.equal((await call("test-owner", "training_preview", preview)).blocking_reason,
      "TRAINING_PROFILE_UNAVAILABLE");
    env.MAP_TRAINING_SOURCE_SHA = sourceSha;
    assert.equal((await call("test-owner", "training_list", {})).machine_state.registrations.find(item => item.registration_id === registrationId).execution_profile_configured, true);
    const configuredList = await call("test-owner", "training_list", {});
    const configuredRegistration = configuredList.machine_state.registrations.find(item => item.registration_id === registrationId);
    assert.equal(configuredRegistration.state, "registered");
    assert.equal(configuredRegistration.can_prepare, true);
    assert.ok(configuredList.next_allowed_actions.includes("training_preview"));
    assert.equal((await call("test-owner", "training_preview", preview)).blocking_reason,
      "TRAINING_QUOTE_UNAVAILABLE");
    env.MAP_TRAINING_HOURLY_MICROUSD = "400000";
    const quoteNow = Math.floor(Date.now() / 1000);
    env.MAP_TRAINING_QUOTE_EXPIRES_AT = String(quoteNow + 31 * 86400);
    assert.equal((await call("test-owner", "training_preview", preview)).blocking_reason,
      "TRAINING_QUOTE_UNAVAILABLE");
    env.MAP_TRAINING_QUOTE_EXPIRES_AT = String(quoteNow + 7 * 86400);
    assert.equal((await call("test-owner", "training_preview", { ...preview, max_cost_microusd: 1 })).blocking_reason,
      "TRAINING_BUDGET_TOO_LOW");
    const l4Evidence = modalAccountEvidence({ gpu: "L4", usageLimitUsd: "1.00",
      hourlyPriceUsd: "0.400000", verifiedAt: quoteNow, expiresAt: quoteNow + 1800 });
    env.MAP_TRAINING_ACCOUNT_EVIDENCE_JSON = JSON.stringify(l4Evidence);
    const plan = await call("test-owner", "training_preview", preview);
    assert.equal(plan.status, "ok");
    assert.equal(plan.machine_state.image_digest, imageDigest);
    assert.equal(plan.machine_state.provider_evidence.evidence_id, l4Evidence.evidence_id);
    assert.equal(plan.machine_state.workspace_usage_limit_usd, "1.00");
    env.MAP_TRAINING_MONTHLY_MICROUSD = "1000001";
    assert.equal((await call("test-owner", "training_preview", preview)).blocking_reason,
      "TRAINING_BUDGET_EXCEEDS_MODAL_PROVIDER_POLICY");
    env.MAP_TRAINING_MONTHLY_MICROUSD = "1000000";
    env.MAP_TRAINING_MODAL_IMAGE_ID = "invalid";
    assert.equal((await call("test-owner", "training_preview", preview)).blocking_reason,
      "TRAINING_PROFILE_UNAVAILABLE");
    env.MAP_TRAINING_MODAL_IMAGE_ID = "im-Abcdefgh1234";
    assert.equal((await call("test-owner", "training_preview", preview)).machine_state.image_digest,
      env.MAP_TRAINING_MODAL_IMAGE_ID);
    delete env.MAP_TRAINING_MODAL_IMAGE_ID;
    assert.equal(plan.machine_state.gpu, "L4");
    assert.equal(plan.machine_state.estimated_cost_microusd, 88889);
    assert.equal(plan.machine_state.executable, false);
    const bySource = { ...args, runtime_seconds: 120, max_cost_microusd: 100000 };
    assert.equal((await call("test-owner", "training_preview", bySource)).blocking_reason,
      "TRAINING_CONFIGURATION_SELECTION_REQUIRED");
    const prepare = { ...preview, idempotency_key: "training-prepare-retry" };
    const saved = await call("test-owner", "training_prepare", prepare);
    assert.match(saved.machine_state.run_id, /^[0-9a-f]{32}$/);
    assert.equal(saved.approved_plan.execution_kind, "map_training");
    assert.equal(saved.approved_plan.control_plane_sha, env.MAP_TRAINING_CONTROL_PLANE_SHA);
    assert.ok(saved.machine_state.expires_at <= Math.floor(Date.now() / 1000) + 600);
    const run = { run_id: saved.machine_state.run_id };
    assert.equal((await call("other-owner", "training_cancel", run)).error, "SITE_USER_NOT_AUTHORIZED");
    assert.equal((await call("test-owner", "training_status", run)).machine_state.state, "prepared");
    assert.equal(saved.machine_state.executable, false);
    assert.deepEqual((await call("test-owner", "training_prepare", prepare)).machine_state, saved.machine_state);
    assert.equal((await call("test-owner", "training_prepare",
      { ...prepare, max_cost_microusd: 200000 })).error, "IDEMPOTENCY_KEY_CONFLICT");
    assert.equal((await call("other-owner", "training_prepare", prepare)).error,
      "SITE_USER_NOT_AUTHORIZED");
    const cancelled = await call("test-owner", "training_cancel", run);
    assert.equal(cancelled.machine_state.state, "cancelled");
    assert.deepEqual(await call("test-owner", "training_cancel", run), cancelled);
    assert.equal((await call("test-owner", "training_prepare", prepare)).machine_state.state, "cancelled");
    const now = Math.floor(Date.now() / 1000);
    await assert.rejects(claimTrainingDispatch(env.DB, "test-owner", run.run_id,
      saved.machine_state.plan_fingerprint, now, 100000, null),
    { message: "TRAINING_AUTHORIZATION_INVALID" });
    await assert.rejects(claimTrainingDispatch(env.DB, "test-owner", run.run_id,
      saved.machine_state.plan_fingerprint, now, 1000001, null),
    { message: "TRAINING_BUDGET_NOT_CONFIGURED" });
    const fresh = (await call("test-owner", "training_prepare",
      { ...prepare, idempotency_key: "training-prepare-fresh" })).machine_state;
    const authorizePlan = async (plan) => {
      const challenge = await issueTrainingChallenge(env.DB, "test-owner", plan.run_id,
        plan.plan_fingerprint, env.MAP_TRAINING_CONTROL_PLANE_SHA, now);
      assert.ok(challenge);
      assert.equal(await confirmTrainingChallenge(env.DB, "test-owner", plan.run_id,
        plan.plan_fingerprint, env.MAP_TRAINING_CONTROL_PLANE_SHA, challenge.token, now), true);
    };
    const authorizationPageUrl = `${siteOrigin}/authorize-training?run_id=${fresh.run_id}&plan_fingerprint=${fresh.plan_fingerprint}`;
    const authorizationPage = await worker.fetch(new Request(authorizationPageUrl, {
      headers: { "oai-authenticated-user-id": "test-owner" },
    }), env);
    assert.equal(authorizationPage.status, 200);
    const authorizationHtml = await authorizationPage.text();
    assert.match(authorizationHtml, /unjuno\/model-as-a-paper/);
    assert.match(authorizationHtml, /Modal \/ L4 × 1/);
    assert.match(authorizationHtml, /<dd>papers<\/dd>/);
    assert.match(authorizationHtml, /<dd>map44m-first<\/dd>/);
    assert.match(authorizationHtml, /<dd>100<\/dd>/);
    const challengeToken = authorizationHtml.match(/name="challenge" value="([0-9a-f]{64})"/)?.[1];
    assert.ok(challengeToken);
    const confirmationResponse = await worker.fetch(new Request(`${siteOrigin}/authorize-training`, {
      method: "POST",
      headers: { "oai-authenticated-user-id": "test-owner", origin: siteOrigin,
        "content-type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ run_id: fresh.run_id, plan_fingerprint: fresh.plan_fingerprint,
        challenge: challengeToken, confirm: "yes" }),
    }), env);
    assert.equal(confirmationResponse.status, 200);
    assert.match(await confirmationResponse.text(), /学習計画を承認しました/);
    const freshAuthorization = db.prepare(`SELECT * FROM training_authorizations WHERE plan_id=?`).get(fresh.run_id);
    const claim = () => claimTrainingDispatch(env.DB, "test-owner", fresh.run_id,
      fresh.plan_fingerprint, now, 100000, freshAuthorization);
    const concurrentClaims = await Promise.all([claim(), claim()]);
    assert.equal(concurrentClaims.filter(Boolean).length, 1);
    assert.equal(await claim(), null);
    const second = (await call("test-owner", "training_prepare",
      { ...prepare, idempotency_key: "training-monthly-limit" })).machine_state;
    await authorizePlan(second);
    const secondAuthorization = db.prepare(`SELECT * FROM training_authorizations WHERE plan_id=?`).get(second.run_id);
    assert.equal(await claimTrainingDispatch(env.DB, "test-owner", second.run_id,
      second.plan_fingerprint, now, 100000, secondAuthorization), null);
    db.prepare("UPDATE training_plans SET cleanup_confirmed_at=? WHERE id=?").run(now, fresh.run_id);
    assert.ok(await claimTrainingDispatch(env.DB, "test-owner", second.run_id,
      second.plan_fingerprint, now, 200000, secondAuthorization));
    db.prepare("UPDATE training_plans SET cleanup_confirmed_at=? WHERE id=?").run(now, second.run_id);
    assert.equal((await call("test-owner", "training_cancel",
      { run_id: fresh.run_id })).error, "PROVIDER_ADAPTER_UNAVAILABLE");
    assert.equal(db.prepare("SELECT cancelled_at FROM training_plans WHERE id=?")
      .get(fresh.run_id).cancelled_at, null);
    const candidate = await call("test-owner", "training_prepare",
      { ...prepare, idempotency_key: "training-submit-transport" });
    const submission = { run_id: candidate.machine_state.run_id,
      plan_fingerprint: candidate.machine_state.plan_fingerprint, approved_plan: candidate.approved_plan };
    let sends = 0;
    const transport = async (_env, owner, tool, args) => {
      sends++;
      assert.equal(owner, "test-owner");
      assert.equal(tool, "training_submit");
      assert.deepEqual(args.plan, { ...candidate.approved_plan, run_id: submission.run_id });
      assert.equal(args.authorization.owner, owner);
      assert.equal(args.authorization.authorized_by, owner);
      assert.equal(args.authorization.run_id, submission.run_id);
      assert.equal(args.authorization.plan_fingerprint, submission.plan_fingerprint);
      assert.equal(args.authorization.authorization_source, "chatgpt_mcp_write_confirmation");
      assert.equal(Object.hasOwn(args.authorization, "consumed_at"), false);
      assert.deepEqual(Object.keys(args.authorization).sort(), [
        "authorization_id", "authorization_source", "authorization_reference", "decision_record_id",
        "authorized_by", "control_plane_sha", "target_repository", "target_sha", "image_digest",
        "provider", "provider_resource_id", "gpu_count", "runtime_seconds", "max_cost_microusd",
        "authorized_at", "expires_at", "owner", "run_id", "plan_fingerprint",
      ].sort());
      throw new Error("simulated lost response");
    };
    assert.equal((await submitTrainingPlan(env, "test-owner", submission, transport, () => true)).blocking_reason,
      "TRAINING_ADMISSION_DISABLED");
    env.MAP_TRAINING_ADMISSION_ENABLED = "true";
    env.MAP_TRAINING_MONTHLY_MICROUSD = "300000";
    await assert.rejects(submitTrainingPlan(env, "other-owner", submission, transport, () => true),
      { message: "RUN_NOT_FOUND" });
    await assert.rejects(submitTrainingPlan(env, "test-owner",
      { ...submission, approved_plan: { ...submission.approved_plan, runtime_seconds: 121 } },
      transport, () => true), { message: "INVALID_ARGUMENTS" });
    assert.equal((await submitTrainingPlan(env, "test-owner", submission, transport, () => true))
      .blocking_reason, "TRAINING_RUNTIME_MISMATCH");
    assert.equal(sends, 0);
    env.MAP_TRAINING_RUNTIME_SECONDS = "120";
    configureProviderAdapterTestEnvironment(env, "trainingAuthorization");
    const readyStatus = await call("test-owner", "training_status", { run_id: submission.run_id });
    assert.ok(readyStatus.next_allowed_actions.includes("training_submit"),
      "the exact-plan submit action is available; its authorization source is enforced during submission");
    assert.equal(readyStatus.machine_state.authorization_state, "required");
    assert.equal(readyStatus.machine_state.authorization_url, undefined);
    const oauthStatus = await handleTrainingTool("training_status", { run_id: submission.run_id }, {
      env, owner: "test-owner", delegate: transport, isConfigured: () => true,
      getSourceToken: async () => null, authMethod: "mcp_oauth",
    });
    assert.equal(oauthStatus.machine_state.authorization_url,
      `${siteOrigin}/authorize-training?run_id=${submission.run_id}&plan_fingerprint=${submission.plan_fingerprint}`);
    assert.equal(oauthStatus.next_allowed_actions.includes("training_submit"), false,
      "generic OAuth status must not advertise submit before Site authorization");
    const oauthPrepared = await handleTrainingTool("training_prepare", {
      ...prepare, idempotency_key: "training-prepare-generic-oauth",
    }, { env, owner: "test-owner", delegate: transport, isConfigured: () => true,
      getSourceToken: async () => null, authMethod: "mcp_oauth" });
    assert.equal(oauthPrepared.machine_state.authorization_url,
      `${siteOrigin}/authorize-training?run_id=${oauthPrepared.machine_state.run_id}&plan_fingerprint=${oauthPrepared.machine_state.plan_fingerprint}`);
    assert.equal(oauthPrepared.next_allowed_actions.includes("training_submit"), false,
      "generic OAuth prepare must not advertise submit before Site authorization");
    await authorizePlan(oauthPrepared.machine_state);
    const authorizedOauthStatus = await handleTrainingTool("training_status",
      { run_id: oauthPrepared.machine_state.run_id }, { env, owner: "test-owner",
        delegate: transport, isConfigured: () => true, getSourceToken: async () => null,
        authMethod: "mcp_oauth" });
    assert.ok(authorizedOauthStatus.next_allowed_actions.includes("training_submit"));
    assert.equal(authorizedOauthStatus.machine_state.authorization_state, "authorized");
    assert.equal(authorizedOauthStatus.machine_state.authorization_url, undefined);
    env.MAP_TRAINING_ACCOUNT_EVIDENCE_JSON = JSON.stringify(modalAccountEvidence({
      gpu: "L4", usageLimitUsd: "1.00", hourlyPriceUsd: "0.400000",
      creditsUsedUsd: "0.80", verifiedAt: quoteNow, expiresAt: quoteNow + 1800,
    }));
    assert.equal((await submitTrainingPlan(env, "test-owner", submission, transport, () => true))
      .blocking_reason, "MAP_TRAINING_ACCOUNT_EVIDENCE_STALE_OR_MISMATCHED");
    assert.equal(sends, 0);
    env.MAP_TRAINING_ACCOUNT_EVIDENCE_JSON = JSON.stringify(l4Evidence);
    const genericOAuthSubmit = await submitTrainingPlan(env, "test-owner", submission,
      transport, () => true, () => null, "mcp_oauth");
    assert.equal(genericOAuthSubmit.blocking_reason, "TRAINING_AUTHORIZATION_REQUIRED");
    assert.equal(genericOAuthSubmit.machine_state.authorization_url,
      `${siteOrigin}/authorize-training?run_id=${submission.run_id}&plan_fingerprint=${submission.plan_fingerprint}`);
    assert.equal(db.prepare("SELECT COUNT(*) AS count FROM training_authorizations WHERE plan_id=?")
      .get(submission.run_id).count, 0,
    "a generic MCP OAuth tool call alone must not create an authorization");
    assert.equal(sends, 0, "generic OAuth cannot dispatch before the owner confirms the exact plan on Sites");
    assert.equal((await submitTrainingPlan(env, "test-owner", submission, transport,
      () => true, () => null, "chatgpt_sites"))
      .machine_state.state, "uncertain");
    const modalReservation = db.prepare(`SELECT source, reserved_microusd FROM modal_compute_budget_reservations WHERE run_id=?`)
      .get(submission.run_id);
    assert.equal(modalReservation.source, "map_training");
    assert.equal(modalReservation.reserved_microusd, 100000,
      "the shared provider ceiling is reserved before dispatch");
    const authorization = db.prepare(`SELECT authorization_source, decision_record_id, authorized_by,
      control_plane_sha, target_repository, target_sha, image_digest, provider, provider_resource_id,
      gpu_count, runtime_seconds, max_cost_microusd, authorized_at, expires_at, consumed_at
      FROM training_authorizations WHERE plan_id=?`).get(submission.run_id);
    assert.equal(authorization.authorization_source, "chatgpt_mcp_write_confirmation");
    assert.equal(authorization.decision_record_id,
      `training-plan:${submission.run_id}:${submission.plan_fingerprint}`);
    assert.equal(authorization.authorized_by, "test-owner");
    assert.equal(authorization.control_plane_sha, env.MAP_TRAINING_CONTROL_PLANE_SHA);
    assert.equal(authorization.target_repository, "unjuno/model-as-a-paper");
    assert.equal(authorization.target_sha, sourceSha);
    assert.equal(authorization.provider, "modal");
    assert.equal(authorization.provider_resource_id, "gpu-control-map-training/train_map");
    assert.equal(authorization.gpu_count, 1);
    assert.equal(authorization.runtime_seconds, 120);
    assert.equal(authorization.max_cost_microusd, 100000);
    assert.ok(Number.isSafeInteger(authorization.consumed_at));
    assert.ok(authorization.consumed_at >= authorization.authorized_at);
    assert.equal((await submitTrainingPlan(env, "test-owner", submission, transport, () => true))
      .machine_state.state, "dispatching");
    assert.equal(sends, 1);
    const history = await call("test-owner", "training_list", {});
    assert.ok(history.machine_state.runs.some(run => run.run_id === submission.run_id));
    assert.equal(history.machine_state.runs.find(run => run.run_id === submission.run_id).state, "dispatching");
    assert.ok(history.machine_state.runs.every(run => Number.isInteger(run.dispatch_claimed_at)));
    assert.deepEqual(history.next_allowed_actions, ["training_preview", "training_status"]);
    assert.equal((await call("other-owner", "training_list", {})).error, "SITE_USER_NOT_AUTHORIZED");
    assert.equal(await persistTrainingTerminalResult(env.DB, "test-owner", submission.run_id,
      submission.plan_fingerprint, { state: "succeeded", cleanup: "confirmed", gpu_used: true,
        exit_code: 0, checkpoint: { filename: "checkpoint.pt", size_bytes: 1, sha256: "d".repeat(64) },
        metrics: { filename: "metrics.json", size_bytes: 2, sha256: "e".repeat(64), values: { loss: 0.5 } },
        artifacts: [] }, now), true);
    const persisted = JSON.parse(db.prepare("SELECT provider_result_json FROM training_plans WHERE id=?")
      .get(submission.run_id).provider_result_json);
    const { cleanup_state: oldCleanupState, ...oldFields } = persisted;
    db.prepare("UPDATE training_plans SET provider_result_json=? WHERE id=?")
      .run(JSON.stringify({ ...oldFields, cleanup: oldCleanupState }), submission.run_id);
    const recoveredHistory = await call("test-owner", "training_list", {});
    assert.equal(recoveredHistory.machine_state.runs.find(run => run.run_id === submission.run_id).state,
      "succeeded");
    const completedStatus = await call("test-owner", "training_status", { run_id: submission.run_id });
    assert.equal(completedStatus.machine_state.state, "succeeded");
    assert.equal(completedStatus.machine_state.cleanup_state, "confirmed");
    const replayedPrepare = await call("test-owner", "training_prepare",
      { ...prepare, idempotency_key: "training-submit-transport" });
    assert.equal(replayedPrepare.machine_state.run_id, submission.run_id);
    assert.equal(replayedPrepare.machine_state.state, completedStatus.machine_state.state,
      "idempotent prepare must use the persisted lifecycle projection after completion");
    assert.equal(replayedPrepare.machine_state.cleanup_state, completedStatus.machine_state.cleanup_state);
    assert.match(replayedPrepare.human_summary, /既に成功済み/);
    assert.match(replayedPrepare.human_summary, /training_status/);
    const rejectedPlan = await call("test-owner", "training_prepare",
      { ...prepare, idempotency_key: "training-definite-rejection" });
    await authorizePlan(rejectedPlan.machine_state);
    const rejectedArgs = { run_id: rejectedPlan.machine_state.run_id,
      plan_fingerprint: rejectedPlan.machine_state.plan_fingerprint,
      approved_plan: rejectedPlan.approved_plan };
    env.MAP_TRAINING_MONTHLY_MICROUSD = "400000";
    const rejected = await submitTrainingPlan(env, "test-owner", rejectedArgs,
      async () => ({ state: "blocked", reason: "TRAINING_ADMISSION_DISABLED" }), () => true);
    assert.equal(rejected.blocking_reason, "TRAINING_ADMISSION_DISABLED");
    assert.equal(db.prepare("SELECT COUNT(*) AS count FROM modal_compute_budget_reservations WHERE run_id=?")
      .get(rejectedArgs.run_id).count, 0,
    "a definite pre-allocation rejection releases only its unused reservation");
    const rejectedStatus = await call("test-owner", "training_status", { run_id: rejectedArgs.run_id });
    assert.equal(rejectedStatus.machine_state.state, "blocked");
    assert.equal(rejectedStatus.machine_state.reason, "TRAINING_ADMISSION_DISABLED");
    assert.equal(rejectedStatus.machine_state.cleanup_state, "not_required");
    assert.deepEqual(rejectedStatus.next_allowed_actions, []);
    const rejectedList = await call("test-owner", "training_list", {});
    assert.equal(rejectedList.machine_state.runs.find((run) => run.run_id === rejectedArgs.run_id).cleanup_state,
      "not_required");
    assert.equal((await call("other-owner", "training_status",
      { run_id: submission.run_id })).error, "SITE_USER_NOT_AUTHORIZED");
    assert.equal((await call("other-owner", "training_checkpoint",
      { run_id: submission.run_id, offset: 0, max_bytes: 64 })).error, "SITE_USER_NOT_AUTHORIZED");
    assert.equal((await call("other-owner", "training_preview", bySource)).error,
      "SITE_USER_NOT_AUTHORIZED");
    assert.equal((await call("test-owner", "training_preview",
      { ...preview, runtime_seconds: 3001 })).error, "INVALID_ARGUMENTS");
    assert.equal((await call("test-owner", "training_preview",
      { ...preview, runtime_seconds: 121 })).error, "INVALID_ARGUMENTS");
  } finally { close(); }
});
