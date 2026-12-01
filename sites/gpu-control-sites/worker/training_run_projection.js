import { TRAINING_CLEANUP_ORDER, TRAINING_OBSERVATION_STATES, TRAINING_TERMINAL_STATES }
  from "./provider_lifecycle_contract.js";

const TERMINAL_TRAINING_STATES = new Set(TRAINING_TERMINAL_STATES);
const OBSERVABLE_STATES = new Set([...TRAINING_OBSERVATION_STATES, ...TRAINING_TERMINAL_STATES]);

export function isTerminalTrainingState(value) {
  return TERMINAL_TRAINING_STATES.has(value);
}

/** Project persisted provider evidence into one owner-visible training state. */
export function projectTrainingRun(row, now) {
  const providerResultEvidence = readTerminalProviderResultEvidence(row.provider_result_json);
  const observation = readProviderObservation(row.provider_observation_json);
  const terminalObservation = observation && isTerminalTrainingState(observation.state);
  const cleanupConfirmed = row.cleanup_confirmed_at !== null && row.cleanup_confirmed_at !== undefined;
  const providerResult = providerResultEvidence?.cleanup_state === "confirmed" && cleanupConfirmed
    ? providerResultEvidence : null;
  const terminalExecutionState = terminalObservation ? observation.state : providerResultEvidence?.state;
  const state = providerResult ? providerResult.state
    : terminalExecutionState ? "cleanup_pending"
    : observation?.state || (row.cancelled_at !== null && row.cancelled_at !== undefined ? "cancelled"
      : row.dispatch_rejection ? "blocked"
      : row.dispatch_claimed_at !== null && row.dispatch_claimed_at !== undefined ? "dispatching"
      : row.expires_at <= now ? "expired" : "prepared");
  const cleanupState = row.dispatch_claimed_at === null || row.dispatch_claimed_at === undefined ||
      row.dispatch_rejection && !observation && !providerResultEvidence ? "not_required"
    : cleanupConfirmed ? "confirmed"
    : observation?.cleanup_state === "confirmed" || providerResultEvidence?.cleanup_state === "confirmed"
      ? "unknown"
      : observation?.cleanup_state || providerResultEvidence?.cleanup_state || "unknown";

  return {
    state,
    cleanup_state: cleanupState,
    observation,
    ...(state === "cleanup_pending" ? { execution_state: terminalExecutionState } : {}),
    ...(providerResult && cleanupConfirmed ? { provider_result: providerResult } : {}),
  };
}

// Older rows may contain only a terminal result and lack the observation column.
// Use that result to recover lifecycle state, but expose no payload without the
// independent persisted cleanup confirmation below.
function readTerminalProviderResultEvidence(value) {
  if (typeof value !== "string" || value.length > 65536) return null;
  try {
    const result = JSON.parse(value);
    const cleanup = result?.cleanup_state || result?.cleanup || "unknown";
    return result && isTerminalTrainingState(result.state) && Object.hasOwn(TRAINING_CLEANUP_ORDER, cleanup)
      ? { ...result, cleanup_state: cleanup } : null;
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
