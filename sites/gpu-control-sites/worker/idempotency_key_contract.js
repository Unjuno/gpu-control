export const EXPERIMENT_IDEMPOTENCY_KEY_PATTERN = "^[A-Za-z0-9_.:-]{8,128}(?![\\s\\S])";

const EXPERIMENT_IDEMPOTENCY_KEY = new RegExp(EXPERIMENT_IDEMPOTENCY_KEY_PATTERN);

/** Validate caller-supplied idempotency keys for experiment prepare tools. */
export function isValidExperimentIdempotencyKey(value) {
  return typeof value === "string" && EXPERIMENT_IDEMPOTENCY_KEY.test(value);
}
