import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const repositoryRoot = fileURLToPath(new URL("../../../", import.meta.url));
const contract = JSON.parse(readFileSync(`${root}/contracts/provider-lifecycle-states.json`, "utf8"));
const validStates = (states) => Array.isArray(states) && states.length > 0 &&
  states.every((state) => typeof state === "string" && /^[a-z][a-z_]*$/.test(state)) &&
  new Set(states).size === states.length;
const validOrder = (states, order) => order && typeof order === "object" && !Array.isArray(order) &&
  Object.keys(order).length === states.length && states.every((state) =>
    Number.isInteger(order[state]) && order[state] >= 0);
const providerStatesPartitioned = Array.isArray(contract.provider_observation_states) &&
  Array.isArray(contract.provider_terminal_states) && Array.isArray(contract.provider_nonterminal_states) &&
  new Set([...contract.provider_terminal_states, ...contract.provider_nonterminal_states]).size ===
    contract.provider_observation_states.length &&
  contract.provider_observation_states.every((state) =>
    contract.provider_terminal_states.includes(state) !== contract.provider_nonterminal_states.includes(state));
const publicStatesPartitioned = Array.isArray(contract.public_terminal_states) &&
  Array.isArray(contract.public_nonterminal_states) &&
  new Set([...contract.public_terminal_states, ...contract.public_nonterminal_states]).size ===
    contract.public_run_states.length &&
  contract.public_run_states.every((state) =>
    contract.public_terminal_states.includes(state) !== contract.public_nonterminal_states.includes(state));
const providerAdapterRunStatesValid = Array.isArray(contract.provider_adapter_run_states) &&
  Array.isArray(contract.provider_observation_states) &&
  contract.provider_adapter_run_states.length === contract.provider_observation_states.length + 2 &&
  contract.provider_observation_states.every((state) => contract.provider_adapter_run_states.includes(state)) &&
  !contract.provider_observation_states.includes("queued") &&
  !contract.provider_observation_states.includes("uncertain") &&
  contract.provider_adapter_run_states.includes("queued") &&
  contract.provider_adapter_run_states.includes("uncertain") &&
  !contract.provider_adapter_run_states.includes("prepared") &&
  !contract.provider_adapter_run_states.includes("expired");
const trainingReconciliationOrderValid = Array.isArray(contract.training_reconciliation_states) &&
  Array.isArray(contract.training_terminal_states) &&
  validStates(contract.training_reconciliation_states) &&
  validOrder(contract.training_reconciliation_states, contract.training_reconciliation_order) &&
  contract.training_terminal_states.every((state) => contract.training_reconciliation_states.includes(state)) &&
  contract.training_reconciliation_states.every((state, index, states) => {
    const rank = contract.training_reconciliation_order[state];
    const previousRank = index === 0 ? rank : contract.training_reconciliation_order[states[index - 1]];
    return rank >= previousRank && (contract.training_terminal_states.includes(state)
      ? rank === contract.training_reconciliation_order[states.at(-1)]
      : rank < contract.training_reconciliation_order[states.at(-1)]);
  });
if (contract.schema_version !== 1 || !validStates(contract.public_run_states) ||
    !validStates(contract.public_terminal_states) || !validStates(contract.public_nonterminal_states) ||
    !validStates(contract.provider_observation_states) || !validStates(contract.public_cleanup_states) ||
    !validStates(contract.provider_adapter_run_states) || !providerAdapterRunStatesValid ||
    !validStates(contract.provider_terminal_states) || !validStates(contract.provider_nonterminal_states) ||
    !validStates(contract.training_terminal_states) || !validStates(contract.training_observation_states) ||
    !validStates(contract.training_cancellable_states) || !validStates(contract.training_cleanup_states) ||
    !trainingReconciliationOrderValid ||
    !contract.public_terminal_states.every((state) => contract.public_run_states.includes(state)) ||
    !contract.public_nonterminal_states.every((state) => contract.public_run_states.includes(state)) ||
    !contract.training_terminal_states.every((state) => contract.public_terminal_states.includes(state)) ||
    contract.training_observation_states.some((state) => contract.training_terminal_states.includes(state)) ||
    !contract.training_cancellable_states.every((state) => contract.training_observation_states.includes(state)) ||
    !contract.provider_observation_states.every((state) => contract.public_run_states.includes(state)) ||
    !contract.provider_adapter_run_states.every((state) => contract.public_run_states.includes(state)) ||
    !contract.provider_observation_states.every((state) => contract.provider_adapter_run_states.includes(state)) ||
    !providerStatesPartitioned ||
    !contract.provider_terminal_states.every((state) => contract.provider_observation_states.includes(state)) ||
    !contract.provider_nonterminal_states.every((state) => contract.provider_observation_states.includes(state)) ||
    !publicStatesPartitioned ||
    !contract.training_cleanup_states.every((state) => contract.public_cleanup_states.includes(state)) ||
    !validOrder(contract.public_run_states, contract.provider_state_order) ||
    !validOrder(contract.public_cleanup_states, contract.provider_cleanup_order) ||
    !validOrder(contract.training_observation_states, contract.training_observation_order) ||
    !validOrder(contract.training_cleanup_states, contract.training_cleanup_order)) {
  throw new Error("Provider lifecycle state contract is malformed");
}

const js = `// Generated from contracts/provider-lifecycle-states.json.\n` +
  `export const PUBLIC_RUN_STATES = Object.freeze(${JSON.stringify(contract.public_run_states)});\n` +
  `export const PUBLIC_TERMINAL_STATES = Object.freeze(${JSON.stringify(contract.public_terminal_states)});\n` +
  `export const PUBLIC_NONTERMINAL_STATES = Object.freeze(${JSON.stringify(contract.public_nonterminal_states)});\n` +
  `export const PROVIDER_OBSERVATION_STATES = Object.freeze(${JSON.stringify(contract.provider_observation_states)});\n` +
  `export const PROVIDER_ADAPTER_RUN_STATES = Object.freeze(${JSON.stringify(contract.provider_adapter_run_states)});\n` +
  `export const PROVIDER_TERMINAL_STATES = Object.freeze(${JSON.stringify(contract.provider_terminal_states)});\n` +
  `export const PROVIDER_NONTERMINAL_STATES = Object.freeze(${JSON.stringify(contract.provider_nonterminal_states)});\n` +
  `export const PUBLIC_CLEANUP_STATES = Object.freeze(${JSON.stringify(contract.public_cleanup_states)});\n` +
  `export const TRAINING_TERMINAL_STATES = Object.freeze(${JSON.stringify(contract.training_terminal_states)});\n` +
  `export const TRAINING_OBSERVATION_STATES = Object.freeze(${JSON.stringify(contract.training_observation_states)});\n` +
  `export const TRAINING_CANCELLABLE_STATES = Object.freeze(${JSON.stringify(contract.training_cancellable_states)});\n` +
  `export const TRAINING_RECONCILIATION_STATES = Object.freeze(${JSON.stringify(contract.training_reconciliation_states)});\n` +
  `export const TRAINING_CLEANUP_STATES = Object.freeze(${JSON.stringify(contract.training_cleanup_states)});\n` +
  `export const PROVIDER_STATE_ORDER = Object.freeze(${JSON.stringify(contract.provider_state_order)});\n` +
  `export const PROVIDER_CLEANUP_ORDER = Object.freeze(${JSON.stringify(contract.provider_cleanup_order)});\n` +
  `export const TRAINING_OBSERVATION_ORDER = Object.freeze(${JSON.stringify(contract.training_observation_order)});\n` +
  `export const TRAINING_RECONCILIATION_ORDER = Object.freeze(${JSON.stringify(contract.training_reconciliation_order)});\n` +
  `export const TRAINING_CLEANUP_ORDER = Object.freeze(${JSON.stringify(contract.training_cleanup_order)});\n`;
const py = `# Generated from contracts/provider-lifecycle-states.json.\n` +
  `PUBLIC_RUN_STATES = tuple(${JSON.stringify(contract.public_run_states)})\n` +
  `PUBLIC_TERMINAL_STATES = tuple(${JSON.stringify(contract.public_terminal_states)})\n` +
  `PUBLIC_NONTERMINAL_STATES = tuple(${JSON.stringify(contract.public_nonterminal_states)})\n` +
  `PROVIDER_OBSERVATION_STATES = tuple(${JSON.stringify(contract.provider_observation_states)})\n` +
  `PROVIDER_ADAPTER_RUN_STATES = tuple(${JSON.stringify(contract.provider_adapter_run_states)})\n` +
  `PROVIDER_TERMINAL_STATES = tuple(${JSON.stringify(contract.provider_terminal_states)})\n` +
  `PROVIDER_NONTERMINAL_STATES = tuple(${JSON.stringify(contract.provider_nonterminal_states)})\n` +
  `PUBLIC_CLEANUP_STATES = tuple(${JSON.stringify(contract.public_cleanup_states)})\n` +
  `TRAINING_TERMINAL_STATES = tuple(${JSON.stringify(contract.training_terminal_states)})\n` +
  `TRAINING_OBSERVATION_STATES = tuple(${JSON.stringify(contract.training_observation_states)})\n` +
  `TRAINING_CANCELLABLE_STATES = tuple(${JSON.stringify(contract.training_cancellable_states)})\n` +
  `TRAINING_RECONCILIATION_STATES = tuple(${JSON.stringify(contract.training_reconciliation_states)})\n` +
  `TRAINING_CLEANUP_STATES = tuple(${JSON.stringify(contract.training_cleanup_states)})\n` +
  `PROVIDER_STATE_ORDER = ${JSON.stringify(contract.provider_state_order)}\n` +
  `PROVIDER_CLEANUP_ORDER = ${JSON.stringify(contract.provider_cleanup_order)}\n` +
  `TRAINING_OBSERVATION_ORDER = ${JSON.stringify(contract.training_observation_order)}\n` +
  `TRAINING_RECONCILIATION_ORDER = ${JSON.stringify(contract.training_reconciliation_order)}\n` +
  `TRAINING_CLEANUP_ORDER = ${JSON.stringify(contract.training_cleanup_order)}\n`;
const outputs = [[`${root}/worker/provider_lifecycle_contract.js`, js],
  [`${root}/modal/provider_runtime/provider_lifecycle_contract.py`, py],
  [`${repositoryRoot}/gateway/gpu_gateway/provider_lifecycle_contract.py`, py]];
const check = process.argv.includes("--check");
let stale = false;
for (const [path, content] of outputs) {
  let current = "";
  try { current = readFileSync(path, "utf8"); } catch {}
  if (current !== content) {
    stale = true;
    if (!check) writeFileSync(path, content);
  }
}
if (check && stale) {
  console.error("Generated provider lifecycle contract is stale. Run npm run generate:provider-lifecycle-contract.");
  process.exitCode = 1;
} else if (!check) console.log("Generated Worker, Modal, and Gateway provider lifecycle contract modules.");
