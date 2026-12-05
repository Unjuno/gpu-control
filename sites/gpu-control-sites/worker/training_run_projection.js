import { TRAINING_CLEANUP_ORDER, TRAINING_OBSERVATION_STATES, TRAINING_TERMINAL_STATES }
  from "./provider_lifecycle_contract.js";
import { trainingCleanupState } from "./training_cleanup_state.js";
import { parseJsonText } from "./json_codec.js";

const TERMINAL_TRAINING_STATES = new Set(TRAINING_TERMINAL_STATES);
const OBSERVABLE_STATES = new Set([...TRAINING_OBSERVATION_STATES, ...TRAINING_TERMINAL_STATES]);

export function isTerminalTrainingState(value) {
  return TERMINAL_TRAINING_STATES.has(value);
}

/** Project terminal evidence without treating its cleanup claim as proof. */
export function projectTerminalTrainingObservation(executionState, cleanupState, cleanupVerified = false) {
  if (!isTerminalTrainingState(executionState)) return null;
  if (cleanupVerified) return { state: executionState, cleanup_state: "confirmed" };
  const reportedCleanup = Object.hasOwn(TRAINING_CLEANUP_ORDER, cleanupState) && cleanupState !== "confirmed"
    ? cleanupState : "unknown";
  return { state: "cleanup_pending", execution_state: executionState, cleanup_state: reportedCleanup };
}

/** Project persisted provider evidence into one owner-visible training state. */
export function projectTrainingRun(row, now) {
  const providerResultEvidence = readTerminalProviderResultEvidence(row.provider_result_json);
  const observation = readProviderObservation(row.provider_observation_json);
  const terminalObservation = observation && isTerminalTrainingState(observation.state);
  const cleanupConfirmed = row.cleanup_confirmed_at !== null && row.cleanup_confirmed_at !== undefined;
  const providerResult = providerResultEvidence?.cleanup_state === "confirmed" && cleanupConfirmed
    ? providerResultEvidence : null;
  const terminalEvidence = terminalObservation ? observation : providerResultEvidence;
  const terminalProjection = terminalEvidence && projectTerminalTrainingObservation(
    terminalEvidence.state, terminalEvidence.cleanup_state, Boolean(providerResult));
  const state = providerResult ? providerResult.state
    : terminalProjection ? terminalProjection.state
      : observation?.state || (row.cancelled_at !== null && row.cancelled_at !== undefined ? "cancelled"
      : row.dispatch_rejection ? "blocked"
      : row.dispatch_claimed_at !== null && row.dispatch_claimed_at !== undefined ? "dispatching"
      : row.expires_at <= now ? "expired" : "prepared");
  const cleanupState = row.dispatch_claimed_at === null || row.dispatch_claimed_at === undefined ||
      row.dispatch_rejection && !observation && !providerResultEvidence ? "not_required"
    : cleanupConfirmed ? "confirmed"
    : terminalProjection?.cleanup_state || observation?.cleanup_state || providerResultEvidence?.cleanup_state || "unknown";

  return {
    state,
    cleanup_state: cleanupState,
    observation,
    ...(terminalProjection?.execution_state ? { execution_state: terminalProjection.execution_state } : {}),
    ...(providerResult && cleanupConfirmed ? { provider_result: providerResult } : {}),
  };
}

// Older rows may contain only a terminal result and lack the observation column.
// Use that result to recover lifecycle state, but expose no payload without the
// independent persisted cleanup confirmation below.
function readTerminalProviderResultEvidence(value) {
  if (typeof value !== "string" || value.length > 65536) return null;
  try {
    const result = parseJsonText(value);
    const cleanup = trainingCleanupState(result);
    if (!result || !isTerminalTrainingState(result.state) || cleanup === null) return null;
    const { cleanup: legacyCleanup, ...canonicalResult } = result;
    void legacyCleanup;
    return { ...canonicalResult, cleanup_state: cleanup };
  } catch { return null; }
}

function readProviderObservation(value) {
  if (typeof value !== "string" || value.length > 65536) return null;
  try {
    const result = parseJsonText(value);
    const cleanup = trainingCleanupState(result);
    if (!result || !OBSERVABLE_STATES.has(result.state) || cleanup === null) return null;
    const { cleanup: legacyCleanup, ...canonicalResult } = result;
    void legacyCleanup;
    return { ...canonicalResult, cleanup_state: cleanup };
  } catch { return null; }
}
