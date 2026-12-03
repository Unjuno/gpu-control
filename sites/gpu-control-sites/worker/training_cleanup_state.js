import { PUBLIC_CLEANUP_STATES } from "./provider_lifecycle_contract.js";

const CLEANUP_STATES = new Set(PUBLIC_CLEANUP_STATES);

/** Derive cleanup state from the durable dispatch and cleanup timestamps. */
export function persistedTrainingCleanupState(dispatchClaimedAt, cleanupConfirmedAt) {
  if (dispatchClaimedAt === null) return "not_required";
  return cleanupConfirmedAt !== null ? "confirmed" : "unknown";
}

/** Normalize the historical training `cleanup` alias at the adapter boundary. */
export function trainingCleanupState(result) {
  if (!result || typeof result !== "object" || Array.isArray(result)) {
    throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
  }
  const hasCanonical = Object.hasOwn(result, "cleanup_state");
  const hasLegacy = Object.hasOwn(result, "cleanup");
  const canonical = result.cleanup_state;
  const legacy = result.cleanup;
  if ((hasCanonical && !CLEANUP_STATES.has(canonical)) ||
      (hasLegacy && !CLEANUP_STATES.has(legacy)) ||
      (hasCanonical && hasLegacy && canonical !== legacy)) {
    throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
  }
  return hasCanonical ? canonical : hasLegacy ? legacy : "unknown";
}

/** Persist and expose only the canonical field while accepting durable legacy rows. */
export function canonicalTrainingCleanupResult(result) {
  const cleanupState = trainingCleanupState(result);
  const normalized = { ...result, cleanup_state: cleanupState };
  delete normalized.cleanup;
  return normalized;
}
