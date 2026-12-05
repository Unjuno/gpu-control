import assert from "node:assert/strict";
import { generateKeyPairSync, randomBytes } from "node:crypto";
import test from "node:test";
import { submitTrainingPlan } from "./training_submit.js";
import { trainingRuntimeProfileFingerprint } from "./training_contract.js";
import { beginGithubInstallationOAuth, completeGithubInstallationOAuth, createGithubInstallationUrl } from "./github_app_connection.js";
import { createTrainingRegistrationFixture } from "../test-support/training_registration_fixture.js";

test("owner-selected training uses the selected GitHub repository and immutable source", async () => {
  const { db, env, call, close, sourceSha } = createTrainingRegistrationFixture();
  try {
    env.GPU_CONTROL_ALLOWED_USER_IDS = "selected-owner";
    const appKeys = generateKeyPairSync("rsa", { modulusLength: 2048 });
    env.GITHUB_APP_ID = "12345";
    env.GITHUB_APP_SLUG = "gpu-control-source";
    env.GITHUB_APP_PRIVATE_KEY = appKeys.privateKey.export({ type: "pkcs8", format: "pem" });
    env.GITHUB_APP_CLIENT_ID = "Iv1.client-id";
    env.GITHUB_APP_CLIENT_SECRET = "github-app-client-secret-for-tests";
    env.GITHUB_APP_OAUTH_CALLBACK_URL = "https://gpu-control-sites.unjuno.chatgpt.site/github/oauth/callback";
    env.GITHUB_APP_TOKEN_ENCRYPTION_KEY = randomBytes(32).toString("base64url");
    const setup = await createGithubInstallationUrl(env.DB, "selected-owner", env.GITHUB_APP_SLUG, 2_000_000_000);
    const setupState = new URL(setup.authorization_url).searchParams.get("state");
    const auth = await beginGithubInstallationOAuth(env.DB, setupState, "98765", {
      id: "98765", account: { login: "sample-owner" }, repository_selection: "all", suspended_at: null,
      permissions: { contents: "read", metadata: "read" },
    }, env, 2_000_000_001);
    const authState = new URL(auth.authorization_url).searchParams.get("state");
    await completeGithubInstallationOAuth(env, env.DB, authState, {
      access_token: "ghu_aaaaaaaaaaaaaaaaaaaa", refresh_token: "ghr_bbbbbbbbbbbbbbbbbbbb",
      access_expires_in: 28_800, refresh_expires_in: 15_897_600,
    }, async (url) => String(url).endsWith("/user")
      ? new Response(JSON.stringify({ id: 567890, login: "sample-owner" }), { status: 200 })
      : String(url).includes("/user/installations/98765/repositories")
        ? new Response(JSON.stringify({ total_count: 1, repositories: [
          { id: 123, full_name: "sample-owner/sample-model", owner: { login: "sample-owner" } },
        ] }), { status: 200 })
        : String(url).includes("/app/installations/")
        ? new Response(JSON.stringify({ id: "98765", account: { login: "sample-owner" },
          repository_selection: "all", permissions: { contents: "read", metadata: "read" } }), { status: 200 })
        : new Response(JSON.stringify({ total_count: 1, repositories: [
          { id: 123, full_name: "sample-owner/sample-model" },
        ] }), { status: 200 }), 2_000_000_002);
    const ownerCapabilities = await call("selected-owner", "experiment_capabilities", {});
    assert.equal(ownerCapabilities.machine_state.owner_selected_training.github_app_configured, true);
    assert.equal(ownerCapabilities.machine_state.owner_selected_training.github_connected, true);
    assert.equal(Object.hasOwn(ownerCapabilities.machine_state.owner_selected_training, "github_setup_guide_url"), false);
    assert.equal(ownerCapabilities.machine_state.owner_selected_training.blocker, "PROVIDER_ADAPTER_NOT_CONFIGURED");
    assert.deepEqual(ownerCapabilities.machine_state.owner_selected_training.next_actions,
      ["github_repositories", "training_register", "training_preview", "training_list"]);
    const originalFetch = globalThis.fetch;
    const requests = [];
    let installedRepo = "sample-owner/sample-model";
    let lockUnavailable = false;
    globalThis.fetch = async (url, options) => {
      const parsed = new URL(String(url));
      requests.push({ url: parsed, options });
      if (parsed.pathname === "/user") return new Response(JSON.stringify({ id: 567890, login: "sample-owner" }), { status: 200 });
      if (parsed.pathname === "/app/installations/98765") return new Response(JSON.stringify({ id: 98765,
        account: { login: "sample-owner" }, repository_selection: "all", suspended_at: null,
        permissions: { contents: "read", metadata: "read" } }), { status: 200 });
      if (parsed.pathname === "/user/installations/98765/repositories") return new Response(JSON.stringify({
        total_count: 1, repositories: [{ id: 123, full_name: "sample-owner/sample-model" }],
      }), { status: 200 });
      if (parsed.pathname === "/app/installations/98765/access_tokens") {
        const body = options.body ? JSON.parse(options.body) : {};
        if (body.repositories) return new Response(JSON.stringify({ token: "single-repo-token",
          expires_at: new Date(Date.now() + 60 * 60 * 1000).toISOString(),
          permissions: { contents: "read", metadata: "read" },
          repositories: installedRepo.toLowerCase() === `sample-owner/${body.repositories[0].toLowerCase()}`
            ? [{ id: 123, full_name: installedRepo }] : [] }), { status: 201 });
        return new Response(JSON.stringify({ token: "listing-token",
          expires_at: new Date(Date.now() + 60 * 60 * 1000).toISOString(),
          permissions: { contents: "read", metadata: "read" } }), { status: 201 });
      }
      if (parsed.pathname === "/installation/repositories") return new Response(JSON.stringify({
        total_count: 1, repositories: [{ id: 123, full_name: installedRepo, private: true, default_branch: "main" }],
      }), { status: 200 });
      if (/^\/repos\/sample-owner\/[a-z0-9_.-]+$/i.test(parsed.pathname)) {
        const repo = parsed.pathname.split("/").at(-1).toLowerCase();
        if (repo === "sample-model" || repo === "not-selected") return new Response(JSON.stringify({
          id: repo === "sample-model" ? 123 : 124, full_name: `sample-owner/${repo}`,
          owner: { login: "sample-owner" }, private: true, archived: false, default_branch: "main",
        }), { status: 200 });
        return new Response(JSON.stringify({ message: "Not Found" }), { status: 404 });
      }
      if (parsed.pathname === "/repos/sample-owner/sample-model/commits") return new Response(JSON.stringify([
        { sha: "d".repeat(40) },
      ]), { status: 200 });
      if (parsed.pathname === "/repos/sample-owner/sample-model/contents/.gpu-control/experiment.json") {
        const manifest = Buffer.from(JSON.stringify({ schema_version: 1, task: "train",
          entrypoint: "src/train.py", python_version: "3.12", dependencies_lock: "requirements.lock",
          gpu_profiles: ["T4"], outputs: ["checkpoints", "metrics.json"] }));
        return new Response(JSON.stringify({ type: "file", path: ".gpu-control/experiment.json",
          encoding: "base64", size: manifest.length, content: manifest.toString("base64") }), { status: 200 });
      }
      if (parsed.pathname === "/repos/sample-owner/sample-model/contents/requirements.lock") {
        if (lockUnavailable) return new Response("not found", { status: 404 });
        const lock = Buffer.from(`torch==2.11.0 --hash=sha256:${"a".repeat(64)}\n`);
        return new Response(JSON.stringify({ type: "file", path: "requirements.lock",
          encoding: "base64", size: lock.length, content: lock.toString("base64") }), { status: 200 });
      }
      throw new Error(`unexpected mocked GitHub request ${parsed.pathname}`);
    };
    try {
      const selectedRepo = await call("selected-owner", "training_register",
        { repository: "Sample-Owner/Sample-Model" });
      assert.equal(selectedRepo.machine_state.repository, "sample-owner/sample-model");
      assert.equal(selectedRepo.machine_state.commit, "d".repeat(40));
      assert.equal(selectedRepo.machine_state.state, "registered");
      assert.deepEqual(selectedRepo.next_allowed_actions, ["training_preview"]);
      assert.match(selectedRepo.human_summary, /training_previewで実験契約、GPU、runtime、見積もりをまとめて確認/);
      assert.equal(JSON.stringify(selectedRepo).includes("single-repo-token"), false);
      assert.equal(requests.filter((entry) => entry.url.pathname.endsWith("/access_tokens")).length, 1);
      assert.ok(requests.some((entry) => entry.url.pathname === "/repos/sample-owner/sample-model" &&
        entry.options.headers.authorization === "Bearer ghu_aaaaaaaaaaaaaaaaaaaa"),
      "the linked user proves access to the explicitly named repository");
      assert.equal(requests.filter((entry) => entry.url.pathname === "/installation/repositories").length, 0,
        "source registration does not enumerate the installation's full repository set");
      const inspection = await call("selected-owner", "training_inspect",
        { registration_id: selectedRepo.machine_state.registration_id });
      assert.equal(inspection.blocking_reason, "CUSTOM_TRAINING_RUNTIME_NOT_CONNECTED");
      assert.equal(inspection.machine_state.manifest.entrypoint, "src/train.py");
      assert.match(inspection.human_summary, /training_preview/);
      assert.match(inspection.human_summary, /hash-locked依存を検証/);
      assert.deepEqual(inspection.next_allowed_actions, ["training_preview", "training_list"]);
      assert.equal(JSON.stringify(inspection).includes("single-repo-token"), false);
      assert.ok(requests.some((entry) => entry.url.pathname.endsWith("/contents/.gpu-control/experiment.json") &&
        entry.options.headers.authorization === "Bearer single-repo-token"));
      lockUnavailable = true;
      const missingLock = await call("selected-owner", "training_inspect",
        { registration_id: selectedRepo.machine_state.registration_id });
      assert.equal(missingLock.blocking_reason, "TRAINING_MANIFEST_OR_LOCK_INVALID");
      assert.equal(missingLock.machine_state.dependency_lock.state, "unavailable");
      assert.match(missingLock.human_summary, /依存lockは見つからないか取得・検証できませんでした/);
      assert.doesNotMatch(missingLock.human_summary, /hash-locked依存を検証しました/);
      lockUnavailable = false;
      installedRepo = "sample-owner/sample-model";
      env.OWNER_TRAINING_RUNTIME_IMAGE_ID = "im-Abcdefgh1234";
      env.OWNER_TRAINING_HOURLY_MICROUSD = "100000";
      env.OWNER_TRAINING_STAGING_HOURLY_MICROUSD = "100000";
      env.OWNER_TRAINING_QUOTE_EXPIRES_AT = String(Math.floor(Date.now() / 1000) + 600);
      env.OWNER_TRAINING_MAX_RUNTIME_SECONDS = "300";
      env.OWNER_TRAINING_MONTHLY_MICROUSD = "30000000";
      env.OWNER_TRAINING_MAX_COST_MICROUSD = "1000000";
      env.MAP_TRAINING_CONTROL_PLANE_SHA = sourceSha;
      env.OWNER_TRAINING_ADMISSION_ENABLED = "true";
      const readyInspection = await call("selected-owner", "training_inspect",
        { registration_id: selectedRepo.machine_state.registration_id });
      assert.equal(readyInspection.status, "ok");
      assert.equal(readyInspection.blocking_reason, null);
      const customPreview = await call("selected-owner", "training_preview",
        { registration_id: selectedRepo.machine_state.registration_id });
      assert.equal(customPreview.status, "ok", JSON.stringify(customPreview));
      const customPlan = await call("selected-owner", "training_prepare",
        { registration_id: selectedRepo.machine_state.registration_id });
      assert.equal(customPlan.status, "ok");
      assert.equal(customPlan.approved_plan.execution_kind, "owner_selected_python");
      assert.equal(customPlan.machine_state.executable, false);
      assert.ok(!customPlan.next_allowed_actions.includes("training_submit"));
      let unconfirmedSourceTokenRequests = 0;
      let unconfirmedAdapterCalls = 0;
      const unconfirmedSubmit = await submitTrainingPlan(env, "selected-owner", {
        run_id: customPlan.machine_state.run_id,
        plan_fingerprint: customPlan.machine_state.plan_fingerprint,
        approved_plan: customPlan.approved_plan,
      }, async () => { unconfirmedAdapterCalls++; throw new Error("adapter must not be called before authorization"); },
      () => true, async () => { unconfirmedSourceTokenRequests++; return "single-repo-token"; }, "mcp_oauth");
      assert.equal(unconfirmedSubmit.blocking_reason, "TRAINING_AUTHORIZATION_REQUIRED");
      assert.match(unconfirmedSubmit.machine_state.authorization_url,
        new RegExp(`run_id=${customPlan.machine_state.run_id}`));
      assert.equal(unconfirmedSourceTokenRequests, 0,
        "generic OAuth must not mint a GitHub token before exact-plan owner authorization");
      assert.equal(unconfirmedAdapterCalls, 0,
        "generic OAuth must not call the provider adapter before exact-plan owner authorization");
      assert.equal(db.prepare("SELECT dispatch_claimed_at FROM training_plans WHERE id=?")
        .get(customPlan.machine_state.run_id).dispatch_claimed_at, null);
      assert.equal(db.prepare("SELECT COUNT(*) AS count FROM modal_compute_budget_reservations WHERE run_id=?")
        .get(customPlan.machine_state.run_id).count, 0);
      const adapterProfileFingerprint = await trainingRuntimeProfileFingerprint({
        image_id: env.OWNER_TRAINING_RUNTIME_IMAGE_ID,
        hourly_microusd: Number(env.OWNER_TRAINING_HOURLY_MICROUSD),
        staging_hourly_microusd: Number(env.OWNER_TRAINING_STAGING_HOURLY_MICROUSD),
        quote_expires_at: Number(env.OWNER_TRAINING_QUOTE_EXPIRES_AT),
        max_runtime_seconds: Number(env.OWNER_TRAINING_MAX_RUNTIME_SECONDS),
        max_cost_microusd: Number(env.OWNER_TRAINING_MAX_COST_MICROUSD),
        monthly_microusd: Number(env.OWNER_TRAINING_MONTHLY_MICROUSD),
        control_plane_sha: env.MAP_TRAINING_CONTROL_PLANE_SHA,
      });
      db.prepare("UPDATE modal_gpu_admission_policy SET admission_enabled=0 WHERE scope='workspace'").run();
      const budgetPolicyBlocked = await submitTrainingPlan(env, "selected-owner", {
        run_id: customPlan.machine_state.run_id,
        plan_fingerprint: customPlan.machine_state.plan_fingerprint,
        approved_plan: customPlan.approved_plan,
      }, async () => { throw new Error("closed D1 budget policy must block before adapter preflight"); },
      () => true, async () => "single-repo-token");
      assert.equal(budgetPolicyBlocked.blocking_reason, "MODAL_GPU_WORKLOAD_ADMISSION_DISABLED");
      assert.equal(db.prepare("SELECT dispatch_claimed_at FROM training_plans WHERE id=?")
        .get(customPlan.machine_state.run_id).dispatch_claimed_at, null);
      assert.equal(db.prepare("SELECT COUNT(*) AS count FROM training_authorizations WHERE plan_id=?")
        .get(customPlan.machine_state.run_id).count, 0);
      db.prepare("UPDATE modal_gpu_admission_policy SET admission_enabled=1 WHERE scope='workspace'").run();
      db.prepare("DELETE FROM modal_gpu_admission_policy WHERE scope='workspace'").run();
      const missingBudgetPolicy = await submitTrainingPlan(env, "selected-owner", {
        run_id: customPlan.machine_state.run_id,
        plan_fingerprint: customPlan.machine_state.plan_fingerprint,
        approved_plan: customPlan.approved_plan,
      }, async () => { throw new Error("missing D1 budget policy must block before adapter preflight"); },
      () => true, async () => "single-repo-token");
      assert.equal(missingBudgetPolicy.blocking_reason, "MODAL_GPU_WORKLOAD_ADMISSION_POLICY_UNAVAILABLE");
      assert.equal(db.prepare("SELECT dispatch_claimed_at FROM training_plans WHERE id=?")
        .get(customPlan.machine_state.run_id).dispatch_claimed_at, null);
      assert.equal(db.prepare("SELECT COUNT(*) AS count FROM training_authorizations WHERE plan_id=?")
        .get(customPlan.machine_state.run_id).count, 0);
      db.prepare(`INSERT INTO modal_gpu_admission_policy
        (scope, admission_enabled, updated_at) VALUES ('workspace', 1, 0)`).run();
      const preflightBlocked = await submitTrainingPlan(env, "selected-owner", {
        run_id: customPlan.machine_state.run_id,
        plan_fingerprint: customPlan.machine_state.plan_fingerprint,
        approved_plan: customPlan.approved_plan,
      }, async (_env, _owner, tool) => {
        assert.equal(tool, "experiment_capabilities");
        return { machine_state: { owner_selected_training: {
          profile_configured: true, control_plane_configured: true,
          admission_enabled: false, profile_fingerprint: adapterProfileFingerprint,
          blocker: "OWNER_TRAINING_ADMISSION_DISABLED",
        } } };
      }, () => true, async () => "single-repo-token", "chatgpt_sites");
      assert.equal(preflightBlocked.blocking_reason, "OWNER_TRAINING_ADMISSION_DISABLED");
      assert.equal(preflightBlocked.machine_state.adapter_readiness_available, true);
      assert.equal(db.prepare("SELECT dispatch_claimed_at FROM training_plans WHERE id=?")
        .get(customPlan.machine_state.run_id).dispatch_claimed_at, null);
      assert.equal(db.prepare("SELECT COUNT(*) AS count FROM training_authorizations WHERE plan_id=?")
        .get(customPlan.machine_state.run_id).count, 1,
      "the Sites native confirmation is recorded before adapter readiness is checked");
      const profileMismatch = await submitTrainingPlan(env, "selected-owner", {
        run_id: customPlan.machine_state.run_id,
        plan_fingerprint: customPlan.machine_state.plan_fingerprint,
        approved_plan: customPlan.approved_plan,
      }, async () => ({ machine_state: { owner_selected_training: {
        profile_configured: true, control_plane_configured: true, admission_enabled: true,
        profile_fingerprint: "0".repeat(64),
      } } }), () => true, async () => "single-repo-token", "chatgpt_sites");
      assert.equal(profileMismatch.blocking_reason, "OWNER_TRAINING_ADAPTER_PROFILE_MISMATCH");
      assert.equal(db.prepare("SELECT dispatch_claimed_at FROM training_plans WHERE id=?")
        .get(customPlan.machine_state.run_id).dispatch_claimed_at, null);
      assert.equal(db.prepare("SELECT COUNT(*) AS count FROM training_authorizations WHERE plan_id=?")
        .get(customPlan.machine_state.run_id).count, 1);
      const admissionRace = await submitTrainingPlan(env, "selected-owner", {
        run_id: customPlan.machine_state.run_id,
        plan_fingerprint: customPlan.machine_state.plan_fingerprint,
        approved_plan: customPlan.approved_plan,
      }, async () => {
        db.prepare("UPDATE modal_gpu_admission_policy SET admission_enabled=0 WHERE scope='workspace'").run();
        return { machine_state: { owner_selected_training: {
          profile_configured: true, control_plane_configured: true, admission_enabled: true,
          profile_fingerprint: adapterProfileFingerprint,
        } } };
      }, () => true, async () => "single-repo-token", "chatgpt_sites");
      assert.equal(admissionRace.blocking_reason, "TRAINING_DISPATCH_NOT_RESERVED");
      assert.equal(db.prepare("SELECT dispatch_claimed_at FROM training_plans WHERE id=?")
        .get(customPlan.machine_state.run_id).dispatch_claimed_at, null);
      assert.equal(db.prepare("SELECT COUNT(*) AS count FROM training_authorizations WHERE plan_id=? AND consumed_at IS NOT NULL")
        .get(customPlan.machine_state.run_id).count, 0);
      assert.equal(db.prepare("SELECT COUNT(*) AS count FROM modal_compute_budget_reservations WHERE run_id=?")
        .get(customPlan.machine_state.run_id).count, 0,
      "a reservation is removed atomically when GPU admission closes before the claim");
      db.prepare("UPDATE modal_gpu_admission_policy SET admission_enabled=1 WHERE scope='workspace'").run();
      const blockedStatus = await call("selected-owner", "training_status",
        { run_id: customPlan.machine_state.run_id });
      assert.equal(blockedStatus.blocking_reason, "TRAINING_PROVIDER_ADAPTER_NOT_CONFIGURED");
      assert.ok(!blockedStatus.next_allowed_actions.includes("training_submit"));
      await call("selected-owner", "training_cancel", { run_id: customPlan.machine_state.run_id });
      installedRepo = "sample-owner/another-repository";
      assert.equal((await call("selected-owner", "training_register",
        { repository: "sample-owner/not-selected" })).error, "GITHUB_REPOSITORY_NOT_SELECTED");
    } finally { globalThis.fetch = originalFetch; }
    assert.equal((await call("selected-owner", "training_register",
      { repository: "sample-owner/sample-model", command: ["python", "train.py"] })).error, "INVALID_ARGUMENTS");
  } finally { close(); }
});

