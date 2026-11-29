const REPOSITORY = /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;
const SOURCE_SHA = /^[0-9a-f]{40}$/;
const IMAGE_DIGEST = /^sha256:[0-9a-f]{64}$/;
const IMAGE_FINGERPRINT = /^[0-9a-f]{64}$/;

function normalizedString(value, pattern) {
  return typeof value === "string" && pattern.test(value) ? value : null;
}

/** Normalize the immutable source and image identity for the fixed Modal CPU workload. */
export function modalCpuConfiguration(env) {
  return Object.freeze({
    repository: normalizedString(env?.CPU_WORKLOAD_REPOSITORY, REPOSITORY),
    source_sha: normalizedString(env?.CPU_WORKLOAD_SOURCE_SHA, SOURCE_SHA),
    image_digest: normalizedString(env?.CPU_WORKLOAD_IMAGE_DIGEST, IMAGE_DIGEST),
    image_fingerprint: normalizedString(env?.MODAL_WORKLOAD_IMAGE_FINGERPRINT, IMAGE_FINGERPRINT),
  });
}
