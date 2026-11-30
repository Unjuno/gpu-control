/** Shared hard limits for one owner-selected Colab execution and its outputs. */
export const GOOGLE_COLAB_MAX_RUNTIME_SECONDS = 360;
export const GOOGLE_COLAB_MAX_ARTIFACT_BYTES = 50 * 1024 * 1024;
export const GOOGLE_COLAB_MAX_TOTAL_ARTIFACT_BYTES = 100 * 1024 * 1024;
export const GOOGLE_COLAB_MAX_ARTIFACT_COUNT = 16;
export const GOOGLE_COLAB_MAX_RECEIPT_BYTES = 64 * 1024;
export const GOOGLE_COLAB_EXECUTION_TIMEOUT_MS = 600_000;
// The claim outlives the HTTP execution call so concurrent status requests do
// not queue a second non-idempotent call after the first one completes.
export const GOOGLE_COLAB_EXECUTION_CLAIM_LEASE_SECONDS = 630;
