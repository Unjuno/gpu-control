import assert from "node:assert/strict";
import test from "node:test";
import {
  imageDigest,
  modalApiUrl,
  environment,
  capabilities,
  worker
} from "../test-support/worker_integration_fixtures.js";
import { callMcpTool } from "../test-support/mcp_tools_call.js";
import { readFileSync } from "node:fs";
import {
  trainingControlPlaneConfigured,
  trainingRuntimeProfileConfigured,
  trainingRuntimeProfileFingerprint
} from "./training_contract.js";
import { createMigratedSitesDatabase } from "../test-support/migrated_sites_database.js";

test("GitHub App connection tools are owner-scoped and fail closed until configured", async () => {
  const { close, DB } = createMigratedSitesDatabase();
  try {
    const env = { ...environment(), GPU_CONTROL_ALLOWED_USER_IDS: "test-owner", DB };
    const call = async (user, name) => {
      const response = await callMcpTool(worker, env, user, name, {});
      return JSON.parse((await response.json()).result.content[0].text);
    };
    assert.equal((await callMcpTool(worker, env, "unauthorized", "github_connection_status", {})).status, 403);
    const startBlocked = await call("test-owner", "github_connection_start");
    assert.equal(startBlocked.blocking_reason, "GITHUB_APP_NOT_CONFIGURED");
    assert.equal(startBlocked.machine_state.setup_required, true);
    assert.match(startBlocked.machine_state.setup_guide_url, /CHATGPT_SETUP\.md#connecting-an-owner-selected-github-repository$/);
    const connectionStatus = await call("test-owner", "github_connection_status");
    assert.equal(connectionStatus.status, "blocked");
    assert.equal(connectionStatus.blocking_reason, "GITHUB_APP_NOT_CONFIGURED");
    assert.deepEqual(connectionStatus.machine_state, { configured: false, setup_configured: false, connected: false,
      setup_required: true, setup_guide_url: startBlocked.machine_state.setup_guide_url });

    env.GITHUB_APP_ID = "12345";
    env.GITHUB_APP_SLUG = "gpu-control";
    env.GITHUB_APP_PRIVATE_KEY = "test-key-material";
    const oauthSetupBlocked = await call("test-owner", "github_connection_status");
    assert.equal(oauthSetupBlocked.status, "blocked");
    assert.equal(oauthSetupBlocked.blocking_reason, "GITHUB_APP_NOT_CONFIGURED");
    assert.equal(oauthSetupBlocked.machine_state.configured, true);
    assert.equal(oauthSetupBlocked.machine_state.setup_configured, false);
    assert.equal(oauthSetupBlocked.machine_state.setup_required, true);
    assert.equal(oauthSetupBlocked.machine_state.setup_guide_url, startBlocked.machine_state.setup_guide_url);
    assert.deepEqual(oauthSetupBlocked.next_allowed_actions, []);

    const repos = await call("test-owner", "github_repositories");
    assert.equal(repos.blocking_reason, "GITHUB_APP_NOT_CONFIGURED");
    assert.deepEqual(repos.machine_state.repositories, []);
    assert.equal((await call("test-owner", "github_connection_disconnect")).machine_state.disconnected, true);

    const listed = await worker.fetch(new Request("https://site.invalid/mcp", { method: "POST",
      headers: { "content-type": "application/json", "oai-authenticated-user-id": "test-owner" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/list", params: {} }) }), env);
    const body = await listed.json();
    const byName = new Map(body.result.tools.map((tool) => [tool.name, tool]));
    assert.ok(byName.has("github_connection_start"));
    assert.equal(byName.get("github_repositories").annotations.readOnlyHint, true);
    assert.equal(byName.get("github_connection_disconnect").annotations.destructiveHint, true);
    assert.match(byName.get("experiment_capabilities").description, /colab_capabilities/);
    assert.match(byName.get("experiment_capabilities").description, /Google Colab readiness reports owner OAuth connection/);
  } finally { close(); }
});

test("Google Colab connection tools are reachable through authenticated MCP and fail closed until configured", async () => {
  const { close, DB } = createMigratedSitesDatabase();
  try {
    const env = { ...environment(), GPU_CONTROL_ALLOWED_USER_IDS: "test-owner", DB };
    const call = async (user, name, args = {}) => {
      const response = await callMcpTool(worker, env, user, name, args);
      if (response.status !== 200) return { httpStatus: response.status };
      const body = await response.json();
      if (!body.result) return { isError: true, code: body.error?.code };
      return { ...JSON.parse(body.result.content[0].text), isError: body.result.isError };
    };
    assert.equal((await call("unauthorized", "colab_connection_status")).httpStatus, 403);
    assert.deepEqual((await call("test-owner", "colab_connection_status")).machine_state,
      { configured: false, connected: false });
    assert.equal((await call("test-owner", "colab_capabilities")).blocking_reason,
      "GOOGLE_COLAB_OAUTH_NOT_CONFIGURED");
    assert.equal((await call("test-owner", "colab_connection_start")).blocking_reason,
      "GOOGLE_COLAB_OAUTH_NOT_CONFIGURED");
    assert.equal((await call("test-owner", "colab_connection_disconnect")).machine_state.disconnected, false);
    assert.deepEqual(await call("test-owner", "colab_connection_status", { extra: true }),
      { error: "INVALID_ARGUMENTS", isError: true });

    const listed = await worker.fetch(new Request("https://site.invalid/mcp", { method: "POST",
      headers: { "content-type": "application/json", "oai-authenticated-user-id": "test-owner" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 2, method: "tools/list", params: {} }) }), env);
    const tools = new Map((await listed.json()).result.tools.map((tool) => [tool.name, tool]));
    for (const name of ["colab_connection_start", "colab_connection_status", "colab_connection_disconnect", "colab_capabilities"])
      assert.ok(tools.has(name), `${name} is advertised`);
  } finally { close(); }
});

test("root page is a public status surface without granting execution authority", async () => {
  const response = await worker.fetch(new Request("https://gpu-control.example/"), {});
  assert.equal(response.status, 200);
  assert.match(response.headers.get("content-type"), /^text\/html/);
  const body = await response.text();
  assert.match(body, /Viewing this page does not grant execution authority/);
  assert.doesNotMatch(body, /token|secret|credential/i);
});

test("Modal status polling fails closed when the shared provider-call budget is exhausted", async () => {
  const runId = "8".repeat(32);
  const row = { id: runId, state: "running", created_at: 1, updated_at: 2,
    result_json: null, failure_code: null, cleanup_state: "pending", cleanup_receipt_json: null,
    cancel_requested: 0, result_artifact_id: null, result_artifact_sha256: null,
    result_artifact_size: null, lease_id: "sb-123", workload: "tiny-stories-inference-v1",
    repository: "Unjuno/gpu-control", source_sha: "b".repeat(40), image_digest: imageDigest,
    parameters_json: JSON.stringify({ prompt: "Once", max_new_tokens: 1, seed: 1 }),
    fingerprint: "c".repeat(64), runtime_seconds: 10, idempotency_key: "budget-test", provider: "modal_cpu" };
  const env = environment({ admission: "true" });
  env.MODAL_API_URL = modalApiUrl;
  env.MODAL_PROXY_TOKEN_ID = "wk-12345678";
  env.MODAL_PROXY_TOKEN_SECRET = "ws-12345678";
  env.MODAL_WORKLOAD_IMAGE_FINGERPRINT = "d".repeat(64);
  env.BUCKET = { put: async () => {} };
  env.DB.prepare = (sql) => ({ bind() { return {
    first: async () => sql.includes("FROM runs r JOIN plans p") ? { ...row } : null,
    run: async () => sql.includes("modal_status_check_limits") ? { meta: { changes: 0 } } : { meta: { changes: 1 } },
  }; } });
  let providerCalls = 0;
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => { providerCalls++; throw new Error("budgeted status call must not reach Modal"); };
  try {
    const response = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
    const result = JSON.parse((await response.json()).result.content[0].text);
    assert.equal(result.machine_state.state, "running");
    assert.equal(result.machine_state.provider_sync_skipped, "MODAL_STATUS_CHECK_RATE_LIMITED");
    assert.equal(providerCalls, 0);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("read-only capabilities do not call Modal", async () => {
  const env = environment({ admission: "true" });
  env.GPU_CONTROL_ALLOWED_USER_IDS = "test-owner";
  env.MODAL_PROVIDER_ADMISSION_ENABLED = "true";
  env.MODAL_API_URL = modalApiUrl;
  env.MODAL_PROXY_TOKEN_ID = "wk-" + "t".repeat(16);
  env.MODAL_PROXY_TOKEN_SECRET = "ws-" + "s".repeat(16);
  env.MODAL_WORKLOAD_IMAGE_FINGERPRINT = "f".repeat(64);
  env.BUCKET = { put: async () => {} };
  const originalFetch = globalThis.fetch;
  let providerCalls = 0;
  try {
    globalThis.fetch = async () => { providerCalls++; throw new Error("read-only capabilities must not call Modal"); };
    const result = await capabilities(env);
    assert.equal(result.machine_state.provider_ready, null);
    assert.equal(result.machine_state.provider_configured, true);
    assert.deepEqual(result.machine_state.provider_health_checks, { configured: true, deferred_until_authorized_submit: true });
    assert.equal(result.machine_state.available, true);
    assert.deepEqual(result.machine_state.owner_access, {
      configured: true, allowed_owner_count: 1, scope: "single_owner", current_owner_authorized: true,
    });
    assert.deepEqual(result.machine_state.owner_selected_training, {
      execution_kind: "owner_selected_python",
      compute_provider: "modal_gpu",
      repository_access: "authenticated_owner_selected_github_repositories",
      requires_manifest: ".gpu-control/experiment.json",
      requires_hash_locked_dependencies: true,
      registration_id_is_internal: true,
      ask_user_for_registration_id: false,
      github_app_configured: false,
      github_connected: false,
      adapter_configured: false,
      site_profile_configured: false,
      site_control_plane_configured: false,
      admission_enabled: false,
      provider_budget_policy_ready: true,
      provider_budget_admission_enabled: false,
      budget_policy: { state: "ready", provider: "modal", scope: "modal_compute_shared_across_routes",
        monthly_limit_usd: "30.00", per_run_limit_usd: "1.00" },
      plan_budget_admissible: false,
      adapter_readiness_available: false,
      adapter_profile_configured: false,
      adapter_control_plane_configured: false,
      adapter_admission_enabled: false,
      adapter_profile_matches: false,
      ready_to_prepare: false,
      paid_fallback_allowed: false,
      github_setup_guide_url: "https://github.com/Unjuno/gpu-control/blob/main/docs/CHATGPT_SETUP.md#connecting-an-owner-selected-github-repository",
      next_actions: [],
      blocker: "GITHUB_APP_NOT_CONFIGURED",
    });
    assert.deepEqual(result.providers.map((provider) => provider.id),
      ["modal_cpu", "modal_gpu", "runpod_gpu", "kaggle", "huggingface_space", "google_colab"]);
    assert.equal(result.providers[1].enabled, false);
    assert.equal(result.providers[1].configured, false);
    assert.equal(result.provider_budgets[0].provider, "modal");
    assert.deepEqual(result.provider_budgets[0].routes, ["modal_cpu", "modal_gpu"]);
    assert.equal(result.provider_budgets[0].monthly_limit_usd, "30.00");
    assert.equal(result.provider_budgets[0].per_run_limit_usd, "1.00");
    assert.deepEqual(result.workloads.map((workload) => workload.id),
      ["tiny-stories-inference-v1", "runpod-gpu-canary-v1", "modal-gpu-vector-add-v1",
        "orbitune-kaggle-100-step-v1", "orbitune-zero-gpu-eval-v1"]);
    assert.deepEqual(result.provider_budgets.slice(2), [
      { provider: "kaggle", policy_available: true, scope: "registered_free_workload_policy",
        monthly_limit_usd: "0.00", per_run_limit_usd: "0.00",
        paid_fallback_allowed: false },
      { provider: "huggingface_space", policy_available: true, scope: "registered_free_workload_policy",
        monthly_limit_usd: "0.00", per_run_limit_usd: "0.00",
        paid_fallback_allowed: false },
    ]);
    assert.equal(providerCalls, 0);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("owner runtime profile validation and fingerprint match the shared cross-runtime contract", async () => {
  const contract = JSON.parse(readFileSync(new URL("../contracts/owner-training-profile-cases.json", import.meta.url), "utf8"));
  assert.equal(contract.schema_version, 1);
  for (const item of contract.cases) {
    assert.equal(trainingRuntimeProfileConfigured(item.config, contract.now), item.profile_configured, item.name);
  }
  assert.equal(await trainingRuntimeProfileFingerprint(contract.cases[0].config, contract.now),
    contract.expected_fingerprint);
  assert.equal(trainingControlPlaneConfigured("1".repeat(40)), true);
  assert.equal(trainingControlPlaneConfigured("bad"), false);
});

test("capabilities exposes all provider routes and enables only configured routes", async () => {
  const env = environment();
  env.PROVIDER_ADAPTER_URL = "https://unjuno--gpu-control-provider-adapter-provider-adapter-api.us-east.modal.run";
  env.PROVIDER_ADAPTER_KEY_ID = "sites-v1";
  env.PROVIDER_ADAPTER_HMAC_KEY_B64 = Buffer.alloc(32, 7).toString("base64");
  env.PROVIDER_ADAPTER_PROXY_TOKEN_ID = "wk-adaptertest123";
  env.PROVIDER_ADAPTER_PROXY_TOKEN_SECRET = "ws-adaptertestsecret123";
  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => new Response(JSON.stringify({
      schema_version: 2, status: "ok", human_summary: "Configured.",
      next_allowed_actions: ["experiment_prepare"], blocking_reason: null,
      provider_budget_policy_state: "unavailable",
      provider_budgets: [{ provider: "modal", modal_gpu_admission_enabled: true,
        monthly_limit_usd: "999.00", per_run_limit_usd: "99.00" }],
      machine_state: { owner_selected_training: { profile_configured: true, control_plane_configured: true,
        admission_enabled: false, provider_budget_policy_state: "unavailable",
        provider_budget_admission_enabled: true,
        budget_policy: { state: "unavailable" },
        provider_budgets: [{ provider: "modal", monthly_limit_usd: "999.00" }],
        profile_fingerprint: "9".repeat(64),
        ready: false, blocker: "OWNER_TRAINING_ADMISSION_DISABLED" }, providers: [
        { id: "kaggle", configured: true, paid_fallback: false },
        { id: "huggingface_space", configured: false, paid_fallback: false },
        { id: "modal_gpu", configured: true, paid_fallback: false },
      ], workloads: ["orbitune-kaggle-100-step-v1", "orbitune-zero-gpu-eval-v1", "modal-gpu-vector-add-v1"] },
    }), { status: 200, headers: { "content-type": "application/json" } });
    const result = await capabilities(env);
    assert.deepEqual(result.providers.map((provider) => provider.id),
      ["modal_cpu", "modal_gpu", "runpod_gpu", "kaggle", "huggingface_space", "google_colab"]);
    assert.equal(result.providers[1].configured, true);
    assert.equal(result.providers[1].enabled, false);
    assert.equal(result.providers[1].blocker, "MODAL_GPU_WORKLOAD_ADMISSION_DISABLED");
    assert.equal(result.providers[3].enabled, true);
    assert.equal(result.providers[3].blocker, null);
    assert.equal(result.providers[4].enabled, false);
    assert.equal(result.providers[4].blocker, "FREE_PROVIDER_NOT_CONFIGURED");
    assert.equal(result.machine_state.owner_selected_training.adapter_configured, true);
    assert.equal(result.machine_state.owner_selected_training.site_profile_configured, false);
    assert.equal(result.machine_state.owner_selected_training.site_control_plane_configured, false);
    assert.equal(result.machine_state.owner_selected_training.adapter_profile_configured, true);
    assert.equal(result.machine_state.owner_selected_training.adapter_control_plane_configured, true);
    assert.equal(result.machine_state.owner_selected_training.adapter_readiness_available, true);
    assert.equal(result.machine_state.owner_selected_training.admission_enabled, false);
    assert.equal(result.machine_state.owner_selected_training.ready_to_prepare, false);
    assert.equal(result.machine_state.owner_selected_training.blocker, "GITHUB_APP_NOT_CONFIGURED");
    assert.equal(result.machine_state.owner_selected_training.budget_policy.state, "ready");
    assert.equal(result.machine_state.owner_selected_training.plan_budget_admissible, false);
    assert.equal(result.provider_budgets[0].monthly_limit_usd, "30.00");
    assert.equal(Object.hasOwn(result.provider_adapter.capabilities, "provider_budgets"), false);
    assert.equal(Object.hasOwn(result.provider_adapter.capabilities, "provider_budget_policy_state"), false);
    assert.equal(Object.hasOwn(result.provider_adapter.capabilities.machine_state.owner_selected_training,
      "provider_budgets"), false);
    assert.equal(Object.hasOwn(result.provider_adapter.capabilities.machine_state.owner_selected_training,
      "budget_policy"), false);
    assert.equal(Object.hasOwn(result.provider_adapter.capabilities.machine_state.owner_selected_training,
      "provider_budget_admission_enabled"), false);
    assert.equal(JSON.stringify(result).includes("9".repeat(64)), false);
    assert.equal(result.workloads.find((item) => item.id === "orbitune-kaggle-100-step-v1").enabled, true);
    assert.equal(result.workloads.find((item) => item.id === "orbitune-zero-gpu-eval-v1").enabled, false);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
