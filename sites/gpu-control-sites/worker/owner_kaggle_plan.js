import { OWNER_TRAINING_MAX_COST_MICROUSD, OWNER_TRAINING_MAX_MONTHLY_MICROUSD, OWNER_KAGGLE_UPLOAD_SECONDS, OWNER_KAGGLE_KERNEL_PUSH_SECONDS, OWNER_KAGGLE_LARGE_DATASET_MAX_BYTES, ownerKaggleSandboxEstimates } from './training_policy.js';
import { ownerTrainingExecutionConfig } from './training_runtime_profile.js';
import { assessModalTrainingBudget, readProviderBudgetPolicy } from './provider_budget_policy.js';

// Build a saved plan from a server-inspected candidate, never from a raw MCP
// payload. This does not establish quota, provider identity, or admission.
export async function buildOwnerKagglePlan(env, preview, now) {
  const c = preview?.machine_state?.candidate_plan;
  const manifest = preview?.machine_state?.manifest;
  const config = ownerTrainingExecutionConfig(env);
  const image = env.OWNER_KAGGLE_STAGE_IMAGE_ID;
  // Kaggle returns the authenticated personal slug in lowercase. The fixed
  // legacy workload keeps its historical display spelling independently.
  const account = typeof env.OWNER_KAGGLE_ACCOUNT === 'string'
    ? env.OWNER_KAGGLE_ACCOUNT.toLowerCase() : env.OWNER_KAGGLE_ACCOUNT;
  // Leave room inside the same per-run ceiling for an optional, separately
  // reserved artifact export. Existing deployments keep their prior ceiling.
  const configuredStageCeiling = env.OWNER_KAGGLE_STAGE_MAX_MICROUSD;
  const cost = configuredStageCeiling === undefined || configuredStageCeiling === null
    ? config.max_cost_microusd
    : typeof configuredStageCeiling === 'string' && /^[1-9][0-9]{0,6}$/.test(configuredStageCeiling)
      ? Number(configuredStageCeiling) : NaN;
  // Opt-in draft only: submission remains closed until storage and full
  // provider readiness are enforceable. Never derive these bounds from MCP.
  const largeDraft = env.OWNER_KAGGLE_LARGE_INPUT_DRAFT_ENABLED === 'true';
  const verificationSeconds = largeDraft ? 300 : 0;
  const uploadSeconds = largeDraft ? 300 : OWNER_KAGGLE_UPLOAD_SECONDS;
  const estimates = ownerKaggleSandboxEstimates(config.staging_hourly_microusd, verificationSeconds, uploadSeconds);
  const estimate = estimates?.staging;
  if (preview?.blocking_reason !== 'OWNER_SELECTED_PROVIDER_NOT_READY' ||
      preview?.machine_state?.provider !== 'kaggle' || !c || c.execution_kind !== 'owner_selected_python' ||
      c.paid_fallback_allowed !== false || c.requested_gpu_cost_ceiling_microusd !== 0 ||
      !/^[a-f0-9]{32}$/.test(preview.machine_state.registration_id || '') ||
      !/^[a-f0-9]{32}$/.test(c.execution_spec_id || '') ||
      !/^[a-f0-9]{40}$/.test(c.commit || '') ||
      !/^[a-f0-9]{64}$/.test(c.manifest_sha256 || '') || !/^[a-f0-9]{64}$/.test(c.lock_sha256 || '') ||
      typeof c.repository !== 'string' || c.repository !== preview.machine_state.repository ||
      c.commit !== preview.machine_state.commit || c.manifest_sha256 !== preview.machine_state.manifest_sha256 ||
      c.lock_sha256 !== preview.machine_state.dependency_lock?.sha256 ||
      !manifest || typeof manifest !== 'object' || Array.isArray(manifest) ||
      c.entrypoint !== manifest.entrypoint || c.dependencies_lock !== manifest.dependencies_lock ||
      !Number.isSafeInteger(c.runtime_seconds) || c.runtime_seconds < 1 || c.runtime_seconds > 3000 ||
      !['NvidiaTeslaT4', 'NvidiaL4'].includes(c.accelerator) ||
      typeof image !== 'string' || !/^im-[A-Za-z0-9]{8,128}$/.test(image) ||
      typeof account !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9_-]{0,49}$/.test(account) ||
      !/^[a-f0-9]{40}$/.test(config.control_plane_sha || '') ||
      !Number.isSafeInteger(config.max_cost_microusd) || config.max_cost_microusd < 1 ||
      config.max_cost_microusd > OWNER_TRAINING_MAX_COST_MICROUSD ||
      !Number.isSafeInteger(cost) || cost < 1 || cost > OWNER_TRAINING_MAX_COST_MICROUSD ||
      cost > config.max_cost_microusd ||
      !Number.isSafeInteger(config.staging_hourly_microusd) || config.staging_hourly_microusd < 1 ||
      !Number.isSafeInteger(estimate) || !Number.isSafeInteger(estimates?.total) || estimates.total > cost ||
      !Number.isSafeInteger(config.monthly_microusd) || config.monthly_microusd < 1 ||
      config.monthly_microusd > OWNER_TRAINING_MAX_MONTHLY_MICROUSD ||
      !Number.isSafeInteger(config.quote_expires_at) || config.quote_expires_at <= now ||
      config.quote_expires_at > now + 30 * 86400) return null;
  const policy = await readProviderBudgetPolicy(env.DB);
  if (!assessModalTrainingBudget(policy, { maxCostMicrousd: cost,
    monthlyLimitMicrousd: config.monthly_microusd, monthlyMaximumMicrousd: OWNER_TRAINING_MAX_MONTHLY_MICROUSD,
    requireRemaining: true, requireGpuAdmission: false }).ready) return null;
  return { execution_kind: 'owner_selected_python', provider: 'kaggle',
    registration_id: preview.machine_state.registration_id, execution_spec_id: c.execution_spec_id,
    repository: c.repository, commit: c.commit, control_plane_sha: config.control_plane_sha,
    manifest, manifest_sha256: c.manifest_sha256, lock_sha256: c.lock_sha256,
    ...(c.experiment_overlay ? {experiment_overlay:c.experiment_overlay} : {}),
    dependencies_lock: c.dependencies_lock, command: ['python', c.entrypoint, ...(manifest.arguments || [])], image_digest: image,
    kaggle_owner: account, accelerator: c.accelerator,
    provider_resource_id: 'gpu-control-provider-adapter/owner_kaggle_stage', gpu_count: 1,
    runtime_seconds: c.runtime_seconds, provider_max_cost_microusd: 0, paid_fallback_allowed: false,
    ...(c.kaggle_runtime_package_names ? {kaggle_runtime_package_names:c.kaggle_runtime_package_names,
      kaggle_runtime_packages:c.runtime_packages} : {}),
    max_cost_microusd: cost, staging_max_cost_microusd: cost, staging_runtime_seconds: 600,
    staging_cpu_cores: 1, staging_memory_mib: 1024, staging_hourly_microusd: config.staging_hourly_microusd,
    estimated_staging_cost_microusd: estimate, dataset_upload_runtime_seconds: uploadSeconds, kernel_push_runtime_seconds: OWNER_KAGGLE_KERNEL_PUSH_SECONDS,
    ...(largeDraft ? {dataset_verification_runtime_seconds:verificationSeconds,
      dataset_source_wheel_bytes_limit:OWNER_KAGGLE_LARGE_DATASET_MAX_BYTES} : {}),
    estimated_total_sandbox_cost_microusd: estimates.total, monthly_budget_microusd: config.monthly_microusd,
    quote_expires_at: config.quote_expires_at };
}
