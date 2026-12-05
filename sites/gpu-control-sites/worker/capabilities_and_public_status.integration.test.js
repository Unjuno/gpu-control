import assert from "node:assert/strict";
import test from "node:test";
import {
  configureProviderAdapterTestEnvironment,
  imageDigest,
  modalApiUrl,
  environment,
  capabilities,
  worker,
} from "../test-support/worker_integration_fixtures.js";
import { callMcpTool } from "../test-support/mcp_tools_call.js";
import { getOwnerTrainingCapability } from "./owner_training_capabilities.js";
import { readFileSync } from "node:fs";
import {
  trainingControlPlaneConfigured,
  trainingRuntimeProfileConfigured,
  trainingRuntimeProfileFingerprint
} from "./training_contract.js";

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
      repository_access: "authenticated_owner_github_app_installation_coverage",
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
      gpu_workload_admission_available: true,
      gpu_workload_admission_enabled: false,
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
      github_setup_guide_url: "https://github.com/Unjuno/gpu-control/blob/main/docs/CHATGPT_SETUP.md#connecting-owner-repositories-on-github",
      next_actions: [],
      blocker: "GITHUB_APP_NOT_CONFIGURED",
    });
    assert.deepEqual(result.providers.map((provider) => provider.id),
      ["modal_cpu", "modal_gpu", "runpod_gpu", "kaggle", "huggingface_space"]);
    assert.equal(result.providers[1].enabled, false);
    assert.equal(result.providers[1].configured, false);
    assert.equal(result.provider_budgets[0].provider, "modal");
    assert.deepEqual(result.provider_budgets[0].routes, ["modal_cpu", "modal_gpu"]);
    assert.equal(result.provider_budgets[0].monthly_limit_usd, "30.00");
    assert.equal(result.provider_budgets[0].per_run_limit_usd, "1.00");
    assert.equal(result.provider_budgets[0].modal_gpu_admission_enabled, false,
      "legacy admission field remains available but is not a route readiness signal");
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

test("owner training budget readiness requires the Modal budget row, not only a ready envelope", async () => {
  const { capability } = await getOwnerTrainingCapability({}, "test-owner", {
    schema_version: 1,
    state: "ready",
    provider_budgets: [{ provider: "runpod_gpu", policy_available: true }],
  });
  assert.equal(capability.provider_budget_policy_ready, false);
  assert.equal(capability.budget_policy.state, "unavailable");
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
  configureProviderAdapterTestEnvironment(env);
  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => new Response(JSON.stringify({
      schema_version: 2, status: "ok", human_summary: "Configured.",
      next_allowed_actions: ["experiment_prepare"], blocking_reason: null,
      machine_state: { owner_selected_training: { profile_configured: true, control_plane_configured: true,
        admission_enabled: false,
        profile_fingerprint: "9".repeat(64),
        ready: false, blocker: "OWNER_TRAINING_ADMISSION_DISABLED" }, providers: [
        { id: "kaggle", configured: true, paid_fallback: false },
        { id: "huggingface_space", configured: false, paid_fallback: false },
        { id: "modal_gpu", configured: true, paid_fallback: false },
      ], workloads: ["orbitune-kaggle-100-step-v1", "orbitune-zero-gpu-eval-v1", "modal-gpu-vector-add-v1"] },
    }), { status: 200, headers: { "content-type": "application/json" } });
    const result = await capabilities(env);
    assert.deepEqual(result.providers.map((provider) => provider.id),
      ["modal_cpu", "modal_gpu", "runpod_gpu", "kaggle", "huggingface_space"]);
    assert.equal(result.providers[1].configured, true);
    assert.equal(result.providers[1].enabled, false);
    assert.equal(result.providers[1].blocker, "MODAL_GPU_WORKLOAD_ADMISSION_DISABLED");
    assert.deepEqual(result.machine_state.modal_gpu_workload_admission, {
      available: true, enabled: false, environment_enabled: false, workspace_enabled: false,
      blocker: "MODAL_GPU_WORKLOAD_ADMISSION_DISABLED",
    });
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
    assert.equal(Object.hasOwn(result.provider_adapter.capabilities.machine_state.owner_selected_training,
      "gpu_workload_admission_enabled"), false);
    assert.equal(JSON.stringify(result).includes("9".repeat(64)), false);
    assert.equal(result.workloads.find((item) => item.id === "orbitune-kaggle-100-step-v1").enabled, true);
    assert.equal(result.workloads.find((item) => item.id === "orbitune-zero-gpu-eval-v1").enabled, false);
    assert.equal(result.workloads.find((item) => item.id === "orbitune-kaggle-100-step-v1").cancellation,
      "provider_api_unavailable_status_only");
    assert.equal(result.workloads.find((item) => item.id === "orbitune-zero-gpu-eval-v1").cancellation,
      "provider_api_unavailable_status_only");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("capabilities fails closed and suppresses provider data when adapter readiness has an unknown field", async () => {
  const env = environment();
  configureProviderAdapterTestEnvironment(env);
  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => new Response(JSON.stringify({
      schema_version: 2, status: "ok", human_summary: "Configured.",
      next_allowed_actions: ["experiment_prepare"], blocking_reason: null,
      machine_state: { owner_selected_training: {
        profile_configured: true, control_plane_configured: true, admission_enabled: true,
        profile_fingerprint: "a".repeat(64), ready: true, blocker: null,
        unexpected_budget_override: "do-not-project",
      }, providers: [], workloads: [] },
    }), { status: 200, headers: { "content-type": "application/json" } });
    const result = await capabilities(env);
    assert.equal(result.provider_adapter.configured, true);
    assert.equal(result.provider_adapter.available, false);
    assert.equal(result.provider_adapter.blocker, "PROVIDER_ADAPTER_UNAVAILABLE");
    assert.equal(result.machine_state.owner_selected_training.blocker,
      "OWNER_TRAINING_ADAPTER_READINESS_UNAVAILABLE");
    assert.equal(JSON.stringify(result).includes("do-not-project"), false);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
