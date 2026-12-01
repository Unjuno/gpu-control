import { TRAINING_CLEANUP_ORDER, TRAINING_OBSERVATION_STATES, TRAINING_TERMINAL_STATES }
  from "./provider_lifecycle_contract.js";

const TERMINAL_TRAINING_STATES = new Set(TRAINING_TERMINAL_STATES);
const OBSERVABLE_STATES = new Set([...TRAINING_OBSERVATION_STATES, ...TRAINING_TERMINAL_STATES]);

export function isTerminalTrainingState(value) {
  return TERMINAL_TRAINING_STATES.has(value);
}

/** Project persisted provider evidence into one owner-visible training state. */
export function projectTrainingRun(row, now) {
  const providerResult = readProviderResult(row.provider_result_json);
  const observation = readProviderObservation(row.provider_observation_json);
  const terminalObservation = observation && isTerminalTrainingState(observation.state);
  const cleanupConfirmed = row.cleanup_confirmed_at !== null && row.cleanup_confirmed_at !== undefined;
  const state = providerResult && cleanupConfirmed ? providerResult.state
    : terminalObservation ? "cleanup_pending"
    : observation?.state || (row.cancelled_at !== null && row.cancelled_at !== undefined ? "cancelled"
      : row.dispatch_rejection ? "blocked"
      : row.dispatch_claimed_at !== null && row.dispatch_claimed_at !== undefined ? "dispatching"
      : row.expires_at <= now ? "expired" : "prepared");
  const cleanupState = row.dispatch_claimed_at === null || row.dispatch_claimed_at === undefined ||
      row.dispatch_rejection && !observation && !providerResult ? "not_required"
    : cleanupConfirmed ? "confirmed"
    : observation?.cleanup_state || "unknown";

  return {
    state,
    cleanup_state: cleanupState,
    observation,
    ...(state === "cleanup_pending" ? { execution_state: observation.state } : {}),
    ...(providerResult && cleanupConfirmed ? { provider_result: providerResult } : {}),
  };
}

function readProviderResult(value) {
  if (typeof value !== "string" || value.length > 65536) return null;
  try {
    const result = JSON.parse(value);
    return result && isTerminalTrainingState(result.state) &&
      (result.cleanup === "confirmed" || result.cleanup_state === "confirmed")
      ? { ...result, cleanup: "confirmed" } : null;
  } catch { return null; }
}

function readProviderObservation(value) {
  if (typeof value !== "string" || value.length > 65536) return null;
  try {
    const result = JSON.parse(value);
    return result && OBSERVABLE_STATES.has(result.state) &&
      Object.hasOwn(TRAINING_CLEANUP_ORDER, result.cleanup_state) ? result : null;
  } catch { return null; }
}
