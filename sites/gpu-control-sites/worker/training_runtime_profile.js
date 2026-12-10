import { trainingControlPlaneSha } from "./training_security_configuration.js";

/** Resolve the owner-selected Modal runtime profile shared by inspection and planning. */
export function ownerTrainingExecutionConfig(env) {
  return {
    image_id: env.OWNER_TRAINING_RUNTIME_IMAGE_ID,
    python_version: env.OWNER_TRAINING_RUNTIME_PYTHON_VERSION,
    hourly_microusd: Number(env.OWNER_TRAINING_HOURLY_MICROUSD),
    staging_hourly_microusd: Number(env.OWNER_TRAINING_STAGING_HOURLY_MICROUSD),
    quote_expires_at: Number(env.OWNER_TRAINING_QUOTE_EXPIRES_AT),
    max_runtime_seconds: Number(env.OWNER_TRAINING_MAX_RUNTIME_SECONDS),
    max_cost_microusd: Number(env.OWNER_TRAINING_MAX_COST_MICROUSD),
    monthly_microusd: Number(env.OWNER_TRAINING_MONTHLY_MICROUSD),
    control_plane_sha: trainingControlPlaneSha(env),
  };
}

/** Resolve the independent live admission gate without treating other values as truthy. */
export function ownerTrainingAdmissionEnabled(env) {
  return env.OWNER_TRAINING_ADMISSION_ENABLED === "true";
}

/** Check configured bounds; source validity is checked during preview. */
export function trainingRuntimeProfileConfigured(executionConfig, now = Math.floor(Date.now() / 1000)) {
  return Boolean(executionConfig &&
    /^im-[A-Za-z0-9]{8,128}$/.test(executionConfig.image_id || "") &&
    ["3.11", "3.12"].includes(executionConfig.python_version) &&
    Number.isSafeInteger(executionConfig.hourly_microusd) && executionConfig.hourly_microusd > 0 &&
    executionConfig.hourly_microusd <= 1_000_000_000 &&
    Number.isSafeInteger(executionConfig.staging_hourly_microusd) &&
    executionConfig.staging_hourly_microusd > 0 && executionConfig.staging_hourly_microusd <= 1_000_000_000 &&
    Number.isSafeInteger(executionConfig.quote_expires_at) && executionConfig.quote_expires_at > now &&
    executionConfig.quote_expires_at <= now + 30 * 86400 &&
    Number.isSafeInteger(executionConfig.max_runtime_seconds) && executionConfig.max_runtime_seconds >= 120 &&
    executionConfig.max_runtime_seconds <= 3000 &&
    Number.isSafeInteger(executionConfig.max_cost_microusd) && executionConfig.max_cost_microusd >= 1 &&
    executionConfig.max_cost_microusd <= 1_000_000 &&
    Number.isSafeInteger(executionConfig.monthly_microusd) && executionConfig.monthly_microusd > 0 &&
    executionConfig.monthly_microusd <= 30_000_000);
}
