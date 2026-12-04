import { PROVIDER_TERMINAL_STATES } from "./provider_lifecycle_contract.js";

const TERMINAL_PROVIDER_STATES = new Set(PROVIDER_TERMINAL_STATES);

export function runCleanupConfirmedAfterTerminal({ state, cleanup_state: cleanupState }) {
  return TERMINAL_PROVIDER_STATES.has(state) && cleanupState === "confirmed";
}

export function successfulRunOutputAvailable(run) {
  return run.state === "succeeded" && runCleanupConfirmedAfterTerminal(run);
}
