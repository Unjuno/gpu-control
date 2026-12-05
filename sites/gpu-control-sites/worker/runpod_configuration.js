import { providerAdapterConfigurationStatus } from "./provider_adapter_client.js";
import { lowercaseHexFragment, lowercaseHexPattern } from "./hex.js";
import { PROVIDER_ROUTES } from "./provider_catalog.js";

const IMAGE_DIGEST_RE = new RegExp(`^[a-z0-9][a-z0-9._/-]{0,199}@sha256:${lowercaseHexFragment(32)}$`);
const GPU_ID_RE = /^[A-Za-z0-9 ._()+-]{3,128}$/;
const PRICE_RE = /^(?:0|[1-9][0-9]?)\.[0-9]{6}$/;
const GPU_POOL_RE = /^[A-Z0-9_]{3,64}$/;
const SOURCE_SHA_RE = new RegExp(lowercaseHexPattern(20));

function validApiKey(value) {
  return typeof value === "string" && value.length >= 20 && value.length <= 512 &&
    !/[\s\x00-\x1f\x7f]/.test(value);
}

/** Read the pinned workload source even when provider transport is unconfigured. */
export function readRunpodWorkloadSourceSha(env) {
  return typeof env?.RUNPOD_WORKLOAD_SOURCE_SHA === "string" && SOURCE_SHA_RE.test(env.RUNPOD_WORKLOAD_SOURCE_SHA)
    ? env.RUNPOD_WORKLOAD_SOURCE_SHA : null;
}

/** Parse RunPod's selected transport and pinned profile without returning secrets. */
export function inspectRunpodConfiguration(env) {
  if (!env || typeof env !== "object") return Object.freeze({ configuration: null, blocker: null });
  const relayRequested = env.RUNPOD_USE_PROVIDER_ADAPTER === "true";
  const relayStatus = relayRequested ? providerAdapterConfigurationStatus(env) : null;
  if (relayRequested && relayStatus !== "configured") {
    return Object.freeze({ configuration: null,
      blocker: relayStatus === "not_configured" ? "RUNPOD_RELAY_NOT_CONFIGURED" : "RUNPOD_RELAY_INVALID" });
  }
  const directKey = validApiKey(env.RUNPOD_API_KEY);
  const relay = relayRequested;
  const image = env.RUNPOD_WORKLOAD_IMAGE;
  const endpointId = PROVIDER_ROUTES.runpod_gpu.endpoint_id;
  const gpuId = env.RUNPOD_GPU_ID;
  const hourlyPriceUsd = env.RUNPOD_SERVERLESS_HOURLY_PRICE_USD;
  const gpuPoolId = env.RUNPOD_SERVERLESS_GPU_POOL_ID;
  const sourceSha = readRunpodWorkloadSourceSha(env);

  if (!(directKey || relay) || typeof image !== "string" || !IMAGE_DIGEST_RE.test(image) ||
      typeof gpuId !== "string" || !GPU_ID_RE.test(gpuId) ||
      typeof hourlyPriceUsd !== "string" || !PRICE_RE.test(hourlyPriceUsd) || Number(hourlyPriceUsd) <= 0 ||
      typeof gpuPoolId !== "string" || !GPU_POOL_RE.test(gpuPoolId) ||
      typeof sourceSha !== "string")
    return Object.freeze({ configuration: null, blocker: null });

  return Object.freeze({ configuration: Object.freeze({ image, endpointId, gpuId,
    maximumHourlyPriceUsd: Number(hourlyPriceUsd), hourlyPriceUsd, gpuPoolId, sourceSha, relay }), blocker: null });
}

/** Compatibility projection for consumers that only need a valid profile. */
export function readRunpodConfiguration(env) {
  return inspectRunpodConfiguration(env).configuration;
}

/** Return the direct credential only to the provider transport owner. */
export function readRunpodApiKey(env) {
  return validApiKey(env?.RUNPOD_API_KEY) ? env.RUNPOD_API_KEY : "";
}

/** Read the cryptographic settings shared by RunPod submission and recovery. */
export function readRunpodCryptographicSettings(env) {
  return Object.freeze({
    accountScopeId: typeof env?.RUNPOD_ACCOUNT_SCOPE_ID === "string" ? env.RUNPOD_ACCOUNT_SCOPE_ID : "",
    accountScopeHmacKeyB64: typeof env?.RUNPOD_ACCOUNT_SCOPE_HMAC_KEY_B64 === "string"
      ? env.RUNPOD_ACCOUNT_SCOPE_HMAC_KEY_B64 : "",
    stateEncryptionKeyB64: typeof env?.RUNPOD_STATE_KEY_B64 === "string" ? env.RUNPOD_STATE_KEY_B64 : "",
  });
}
