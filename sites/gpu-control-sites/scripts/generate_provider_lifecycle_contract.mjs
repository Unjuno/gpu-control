import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const contract = JSON.parse(readFileSync(`${root}/contracts/provider-lifecycle-states.json`, "utf8"));
const validStates = (states) => Array.isArray(states) && states.length > 0 &&
  states.every((state) => typeof state === "string" && /^[a-z][a-z_]*$/.test(state)) &&
  new Set(states).size === states.length;
if (contract.schema_version !== 1 || !validStates(contract.public_run_states) ||
    !validStates(contract.provider_observation_states) || !validStates(contract.public_cleanup_states) ||
    !contract.provider_observation_states.every((state) => contract.public_run_states.includes(state))) {
  throw new Error("Provider lifecycle state contract is malformed");
}

const js = `// Generated from contracts/provider-lifecycle-states.json.\n` +
  `export const PUBLIC_RUN_STATES = Object.freeze(${JSON.stringify(contract.public_run_states)});\n` +
  `export const PROVIDER_OBSERVATION_STATES = Object.freeze(${JSON.stringify(contract.provider_observation_states)});\n` +
  `export const PUBLIC_CLEANUP_STATES = Object.freeze(${JSON.stringify(contract.public_cleanup_states)});\n`;
const py = `# Generated from contracts/provider-lifecycle-states.json.\n` +
  `PUBLIC_RUN_STATES = tuple(${JSON.stringify(contract.public_run_states)})\n` +
  `PROVIDER_OBSERVATION_STATES = tuple(${JSON.stringify(contract.provider_observation_states)})\n` +
  `PUBLIC_CLEANUP_STATES = tuple(${JSON.stringify(contract.public_cleanup_states)})\n`;
const outputs = [[`${root}/worker/provider_lifecycle_contract.js`, js],
  [`${root}/modal/provider_lifecycle_contract.py`, py],
  [`${root}/modal/provider_runtime/provider_lifecycle_contract.py`, py]];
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
} else if (!check) console.log("Generated Worker and Modal provider lifecycle contract modules.");
