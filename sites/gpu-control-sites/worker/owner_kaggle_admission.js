/** Configuration permits a submit preflight; it does not prove live readiness. */
export function ownerKaggleAdmissionConfigured(env) {
  return env?.OWNER_KAGGLE_RELEASE_ENABLED === 'true' &&
    env.OWNER_KAGGLE_ADMISSION_ENABLED === 'true' &&
    env.OWNER_KAGGLE_DATASET_ADMISSION_ENABLED === 'true' &&
    env.OWNER_KAGGLE_KERNEL_ADMISSION_ENABLED === 'true' &&
    env.OWNER_KAGGLE_OUTPUT_READ_ENABLED === 'true';
}

// This is configuration evidence only. The adapter must independently prove
// the verifier is configured before any source Sandbox is claimed.
export function ownerKaggleLargeInputConfigured(env) {
  return ownerKaggleAdmissionConfigured(env) &&
    env?.OWNER_KAGGLE_LARGE_INPUT_RELEASE_ENABLED === 'true' &&
    env?.OWNER_KAGGLE_VERIFY_SENDER_ENABLED === 'true' &&
    env?.OWNER_KAGGLE_STOPPED_FENCE_ENABLED === 'true';
}
