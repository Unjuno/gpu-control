/** Configuration permits a submit preflight; it does not prove live readiness. */
export function ownerKaggleAdmissionConfigured(env) {
  return env?.OWNER_KAGGLE_RELEASE_ENABLED === 'true' &&
    env.OWNER_KAGGLE_ADMISSION_ENABLED === 'true' &&
    env.OWNER_KAGGLE_DATASET_ADMISSION_ENABLED === 'true' &&
    env.OWNER_KAGGLE_KERNEL_ADMISSION_ENABLED === 'true' &&
    env.OWNER_KAGGLE_OUTPUT_READ_ENABLED === 'true';
}
