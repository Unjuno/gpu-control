import { TRAINING_CLEANUP_ORDER } from "./provider_lifecycle_contract.js";

/** Read canonical and historical cleanup fields without accepting conflicts. */
export function trainingCleanupState(result) {
  if (!result || typeof result !== "object" || Array.isArray(result)) return null;
  const hasCanonical = Object.hasOwn(result, "cleanup_state");
  const hasLegacy = Object.hasOwn(result, "cleanup");
  const canonical = result.cleanup_state;
  const legacy = result.cleanup;
  if ((hasCanonical && !Object.hasOwn(TRAINING_CLEANUP_ORDER, canonical)) ||
      (hasLegacy && !Object.hasOwn(TRAINING_CLEANUP_ORDER, legacy)) ||
      (hasCanonical && hasLegacy && canonical !== legacy)) return null;
  return hasCanonical ? canonical : hasLegacy ? legacy : "unknown";
}
