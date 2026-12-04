import { lowercaseHexFragment, lowercaseHexPattern } from "./hex.js";
import { isNamespaceName } from "./namespace_name.js";
const SOURCE_SHA = new RegExp(lowercaseHexPattern(20));
const IMAGE_DIGEST = new RegExp(`^sha256:${lowercaseHexFragment(32)}$`);
const IMAGE_FINGERPRINT = new RegExp(lowercaseHexPattern(32));

function normalizedString(value, pattern) {
  return typeof value === "string" && pattern.test(value) ? value : null;
}

/** Normalize the immutable source and image identity for the fixed Modal CPU workload. */
export function modalCpuConfiguration(env) {
  return Object.freeze({
    repository: isNamespaceName(env?.CPU_WORKLOAD_REPOSITORY) ? env.CPU_WORKLOAD_REPOSITORY : null,
    source_sha: normalizedString(env?.CPU_WORKLOAD_SOURCE_SHA, SOURCE_SHA),
    image_digest: normalizedString(env?.CPU_WORKLOAD_IMAGE_DIGEST, IMAGE_DIGEST),
    image_fingerprint: normalizedString(env?.MODAL_WORKLOAD_IMAGE_FINGERPRINT, IMAGE_FINGERPRINT),
  });
}
