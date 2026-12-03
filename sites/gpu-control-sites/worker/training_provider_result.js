import { canonicalTrainingCleanupResult, trainingCleanupState } from "./training_cleanup_state.js";

const TERMINAL_TRAINING_STATES = new Set(["succeeded", "failed", "cancelled"]);

/** Decode the bounded, durable terminal-result format shared by status and list. */
export function readPersistedTrainingProviderResult(value) {
  if (typeof value !== "string" || value.length > 65536) return null;
  let result;
  try { result = JSON.parse(value); } catch { return null; }
  if (!result || typeof result !== "object" || Array.isArray(result) ||
      !TERMINAL_TRAINING_STATES.has(result.state)) return null;
  try {
    if (trainingCleanupState(result) !== "confirmed") return null;
    return canonicalTrainingCleanupResult(result);
  } catch {
    return null;
  }
}
