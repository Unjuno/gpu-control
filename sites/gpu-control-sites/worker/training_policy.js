/** Authoritative bounds for the reviewed MAP and owner-selected training lanes. */
export const MAP_TRAINING_MAX_COST_MICROUSD = 250_000;
export const MAP_TRAINING_MAX_RUNTIME_SECONDS = 120;
export const MAP_TRAINING_MAX_MONTHLY_MICROUSD = 1_000_000;
export const MAP_TRAINING_WORKSPACE_USAGE_LIMIT_USD = "1.00";
export const OWNER_TRAINING_MAX_MONTHLY_MICROUSD = 30_000_000;
export const OWNER_TRAINING_MAX_COST_MICROUSD = 1_000_000;

export const DEFAULT_MAP_EXECUTION = Object.freeze({
  dataset: "papers",
  run_name: "map44m",
  steps: 100000,
});

// Applies to owner-selected Kaggle dataset staging and uncertain-upload readback.
export const OWNER_KAGGLE_DATASET_MAX_BYTES = 64 * 1024 * 1024;
// The large-input path remains opt-in and requires the separate verifier.
// Keep the previous bound valid for already-persisted, unexpired plans.
export const OWNER_KAGGLE_LARGE_DATASET_MAX_BYTES = 4 * 1024 ** 3;
export const OWNER_KAGGLE_LEGACY_LARGE_DATASET_MAX_BYTES = 1024 ** 3;
export function ownerKaggleDatasetLimit() {
  return { max_source_and_wheel_bytes: OWNER_KAGGLE_DATASET_MAX_BYTES,
    actual_size: 'unknown_until_cpu_staging', over_limit: 'blocked_before_dataset_upload',
    readback_timeout_seconds: 10, readback_completion_guaranteed: false };
}

// The same 1 CPU / 1 GiB rate is used for source, upload, kernel sender and
// optional Dataset verification. This estimate includes 10% headroom; it is
// not a provider cap and excludes other provider, storage and network fees.
export const OWNER_KAGGLE_STAGE_SECONDS = 600;
export const OWNER_KAGGLE_UPLOAD_SECONDS = 60;
export const OWNER_KAGGLE_KERNEL_PUSH_SECONDS = 60;
export function ownerKaggleSandboxEstimates(hourlyMicrousd, verificationSeconds = 0, uploadSeconds = OWNER_KAGGLE_UPLOAD_SECONDS) {
  if (!Number.isSafeInteger(hourlyMicrousd) || hourlyMicrousd < 1 || hourlyMicrousd > 1_000_000_000 ||
      !Number.isSafeInteger(verificationSeconds) || verificationSeconds !== 0 &&
        (verificationSeconds < 30 || verificationSeconds > 600) ||
      !Number.isSafeInteger(uploadSeconds) || ![60,300].includes(uploadSeconds) ||
      uploadSeconds === 300 && verificationSeconds === 0) return null;
  return { staging: Math.ceil(hourlyMicrousd * OWNER_KAGGLE_STAGE_SECONDS / 3240),
    total: Math.ceil(hourlyMicrousd * (OWNER_KAGGLE_STAGE_SECONDS + uploadSeconds + OWNER_KAGGLE_KERNEL_PUSH_SECONDS + verificationSeconds) / 3240) };
}
