import { PUBLIC_CLEANUP_STATES, PROVIDER_TERMINAL_STATES } from "./provider_lifecycle_contract.js";

const TERMINAL_PROVIDER_STATES = new Set(PROVIDER_TERMINAL_STATES);

export function runCleanupConfirmedAfterTerminal({ state, cleanup_state: cleanupState }) {
  return TERMINAL_PROVIDER_STATES.has(state) && cleanupState === "confirmed";
}

/** Read cleanup evidence from the supported provider adapter envelope shapes. */
export function providerResponseCleanupState(response, resultFallback = null) {
  const value = response?.machine_state?.cleanup_state || response?.machine_state?.result?.cleanup_state ||
    response?.result?.cleanup_state || resultFallback?.cleanup_state ||
    (response?.cleanup_confirmed === true ? "confirmed" : "unknown");
  return PUBLIC_CLEANUP_STATES.includes(value) ? value : "unknown";
}

export function successfulRunOutputAvailable(run) {
  return run.state === "succeeded" && runCleanupConfirmedAfterTerminal(run);
}
