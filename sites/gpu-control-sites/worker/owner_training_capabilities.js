import { GITHUB_APP_SETUP_GUIDE_URL, githubAppConfigured, githubAppOwnerConnectionConfigured }
  from "./github_app_configuration.js";
import { getOwnedGithubInstallations } from "./github_app_installation_store.js";
import { callProviderAdapterTool, providerAdapterConfigured } from "./provider_adapter_client.js";
import { trainingControlPlaneConfigured, trainingRuntimeProfileConfigured,
  trainingRuntimeProfileFingerprint } from "./training_contract.js";
import { ownerTrainingAdmissionEnabled, ownerTrainingExecutionConfig } from "./training_runtime_profile.js";
import { trainingControlPlaneSha } from "./training_security_configuration.js";
import { OWNER_TRAINING_MAX_COST_MICROUSD, OWNER_TRAINING_MAX_MONTHLY_MICROUSD } from "./training_policy.js";
import { assessModalTrainingBudget } from "./provider_budget_policy.js";
import { readModalGpuWorkloadAdmission } from "./modal_gpu_policy.js";
import { isOwnerTrainingReadiness } from "./owner_training_readiness.js";

export async function getOwnerTrainingCapability(env, owner, budgetPolicy,
  gpuWorkloadAdmission = null) {
  gpuWorkloadAdmission ??= await readModalGpuWorkloadAdmission(env.DB, env);
  const runtimeConfig = ownerTrainingExecutionConfig(env);
  const modalBudgetAssessment = assessModalTrainingBudget(budgetPolicy, {
    maxCostMicrousd: runtimeConfig.max_cost_microusd,
    monthlyLimitMicrousd: runtimeConfig.monthly_microusd,
    monthlyMaximumMicrousd: OWNER_TRAINING_MAX_MONTHLY_MICROUSD,
  });
  const modalProviderBudget = modalBudgetAssessment.providerBudget;
  const providerBudgetPolicyReady = modalBudgetAssessment.policyAvailable;
  const githubConfigured = githubAppConfigured(env) && githubAppOwnerConnectionConfigured(env);
  let githubConnected = false;
  if (githubConfigured) {
    try { githubConnected = (await getOwnedGithubInstallations(env.DB, owner)).length > 0; }
    catch { githubConnected = false; }
  }
  const admissionEnabled = ownerTrainingAdmissionEnabled(env);
  const adapterConfigured = providerAdapterConfigured(env);
  const siteProfileConfigured = trainingRuntimeProfileConfigured(runtimeConfig);
  const siteControlPlaneConfigured = trainingControlPlaneConfigured(trainingControlPlaneSha(env));
  const siteProfileFingerprint = await trainingRuntimeProfileFingerprint(ownerTrainingExecutionConfig(env));
  const budgetAvailable = modalBudgetAssessment.limitsSatisfied && modalBudgetAssessment.monthlyRemainingPositive &&
    runtimeConfig.max_cost_microusd <= OWNER_TRAINING_MAX_COST_MICROUSD;

  const capability = {
    execution_kind: "owner_selected_python",
    compute_provider: "modal_gpu",
    repository_access: "authenticated_owner_github_app_installation_coverage",
    requires_manifest: ".gpu-control/experiment.json",
    requires_hash_locked_dependencies: true,
    registration_id_is_internal: true,
    ask_user_for_registration_id: false,
    github_app_configured: githubConfigured,
    github_connected: githubConnected,
    ...(!githubConfigured ? { github_setup_guide_url: GITHUB_APP_SETUP_GUIDE_URL } : {}),
    adapter_configured: adapterConfigured,
    site_profile_configured: siteProfileConfigured,
    site_control_plane_configured: siteControlPlaneConfigured,
    admission_enabled: admissionEnabled,
    provider_budget_policy_ready: providerBudgetPolicyReady,
    gpu_workload_admission_available: gpuWorkloadAdmission.available,
    gpu_workload_admission_enabled: gpuWorkloadAdmission.enabled,
    provider_budget_admission_enabled: gpuWorkloadAdmission.workspace_enabled,
    budget_policy: !modalBudgetAssessment.policyAvailable ? {
      state: "unavailable", provider: "modal", scope: "modal_compute_shared_across_routes",
    } : {
      state: modalBudgetAssessment.monthlyRemainingPositive ? "ready" : "exhausted",
      provider: "modal", scope: "modal_compute_shared_across_routes",
      monthly_limit_usd: modalProviderBudget.monthly_limit_usd,
      per_run_limit_usd: modalProviderBudget.per_run_limit_usd,
    },
    plan_budget_admissible: budgetAvailable,
    adapter_readiness_available: false,
    adapter_profile_configured: false,
    adapter_control_plane_configured: false,
    adapter_admission_enabled: false,
    adapter_profile_matches: false,
    ready_to_prepare: false,
    paid_fallback_allowed: false,
    next_actions: !githubConfigured
      ? []
      : !githubConnected
      ? ["github_connection_start"]
      : ["github_repositories", "training_register", "training_preview", "training_list"],
    blocker: !githubConfigured ? "GITHUB_APP_NOT_CONFIGURED"
      : !githubConnected ? "GITHUB_CONNECTION_REQUIRED"
      : !adapterConfigured ? "PROVIDER_ADAPTER_NOT_CONFIGURED" : "OWNER_TRAINING_ADAPTER_READINESS_UNAVAILABLE",
  };

  if (!adapterConfigured) return { capability, adapter_configured: false, adapter_available: false };
  try {
    const delegated = await callProviderAdapterTool(env, owner, "experiment_capabilities", {});
    const adapterCapability = delegated?.machine_state?.owner_selected_training;
    capability.adapter_readiness_available = isOwnerTrainingReadiness(adapterCapability);
    if (!capability.adapter_readiness_available) throw new Error("provider_adapter_readiness_invalid");
    capability.adapter_profile_configured = adapterCapability?.profile_configured === true;
    capability.adapter_control_plane_configured = adapterCapability?.control_plane_configured === true;
    capability.adapter_admission_enabled = adapterCapability?.admission_enabled === true;
    capability.adapter_profile_matches = Boolean(siteProfileFingerprint &&
      adapterCapability?.profile_fingerprint === siteProfileFingerprint);
    capability.ready_to_prepare = githubConfigured && githubConnected && adapterConfigured &&
      siteProfileConfigured && siteControlPlaneConfigured && admissionEnabled &&
      capability.adapter_profile_configured && capability.adapter_control_plane_configured &&
      capability.adapter_admission_enabled && capability.adapter_profile_matches &&
      providerBudgetPolicyReady && gpuWorkloadAdmission.enabled && budgetAvailable;
    capability.blocker = !githubConfigured ? "GITHUB_APP_NOT_CONFIGURED"
      : !githubConnected ? "GITHUB_CONNECTION_REQUIRED"
      : !adapterConfigured ? "PROVIDER_ADAPTER_NOT_CONFIGURED"
      : !siteProfileConfigured ? "OWNER_TRAINING_SITE_PROFILE_NOT_CONFIGURED"
      : !capability.adapter_readiness_available ? "OWNER_TRAINING_ADAPTER_CAPABILITY_UNAVAILABLE"
      : !capability.adapter_profile_configured ? "OWNER_TRAINING_ADAPTER_PROFILE_NOT_CONFIGURED"
      : !siteControlPlaneConfigured || !capability.adapter_control_plane_configured
        ? "TRAINING_AUTHORIZATION_NOT_CONFIGURED"
      : !admissionEnabled || !capability.adapter_admission_enabled
        ? "OWNER_TRAINING_ADMISSION_DISABLED"
      : !providerBudgetPolicyReady ? "PROVIDER_BUDGET_POLICY_UNAVAILABLE"
      : !gpuWorkloadAdmission.available ? "MODAL_GPU_WORKLOAD_ADMISSION_POLICY_UNAVAILABLE"
      : !gpuWorkloadAdmission.enabled ? "MODAL_GPU_WORKLOAD_ADMISSION_DISABLED"
      : !modalBudgetAssessment.monthlyRemainingPositive ? "PROVIDER_BUDGET_EXHAUSTED"
      : !budgetAvailable ? "OWNER_TRAINING_BUDGET_EXCEEDS_PROVIDER_POLICY"
      : !capability.adapter_profile_matches ? "OWNER_TRAINING_ADAPTER_PROFILE_MISMATCH" : null;
    const safeAdapterCapability = { ...(adapterCapability || {}) };
    delete safeAdapterCapability.profile_fingerprint;
    delete safeAdapterCapability.provider_budget_policy_state;
    delete safeAdapterCapability.provider_budget_admission_enabled;
    delete safeAdapterCapability.gpu_workload_admission_enabled;
    delete safeAdapterCapability.budget_policy;
    delete safeAdapterCapability.provider_budgets;
    const safeDelegated = { ...delegated };
    delete safeDelegated.provider_budget_policy_state;
    delete safeDelegated.provider_budgets;
    safeDelegated.machine_state = { ...delegated.machine_state,
      owner_selected_training: adapterCapability ? safeAdapterCapability : adapterCapability };
    if (capability.ready_to_prepare) {
      capability.next_actions = ["github_repositories", "training_register", "training_preview", "training_prepare", "training_list"];
    }
    return { capability, adapter_configured: true, adapter_available: true,
      adapter_capabilities: safeDelegated,
      adapter_providers: Array.isArray(delegated?.machine_state?.providers)
        ? delegated.machine_state.providers : [] };
  } catch {
    capability.blocker = "OWNER_TRAINING_ADAPTER_READINESS_UNAVAILABLE";
    return { capability, adapter_configured: true, adapter_available: false };
  }
}
