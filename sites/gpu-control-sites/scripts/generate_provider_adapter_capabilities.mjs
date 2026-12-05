import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const contract = JSON.parse(readFileSync(`${root}/contracts/provider-adapter-capabilities.json`, "utf8"));
const validFields = (fields) => Array.isArray(fields) && fields.length > 0 &&
  fields.every((field) => typeof field === "string" && /^[a-z][a-z_]*$/.test(field)) &&
  new Set(fields).size === fields.length;
if (Object.keys(contract).sort().join(",") !== "machine_state_fields,provider_fields,schema_version" ||
    contract.schema_version !== 1 || !validFields(contract.machine_state_fields) ||
    !validFields(contract.provider_fields)) {
  throw new Error("Provider adapter capabilities contract is malformed");
}
const js = `// Generated from contracts/provider-adapter-capabilities.json.\n` +
  `export const PROVIDER_ADAPTER_CAPABILITIES_SCHEMA_VERSION = ${contract.schema_version};\n` +
  `export const PROVIDER_ADAPTER_CAPABILITY_STATE_FIELDS = Object.freeze(${JSON.stringify(contract.machine_state_fields)});\n` +
  `export const PROVIDER_ADAPTER_CAPABILITY_PROVIDER_FIELDS = Object.freeze(${JSON.stringify(contract.provider_fields)});\n`;
const py = `# Generated from contracts/provider-adapter-capabilities.json.\n` +
  `PROVIDER_ADAPTER_CAPABILITIES_SCHEMA_VERSION = ${contract.schema_version}\n` +
  `PROVIDER_ADAPTER_CAPABILITY_STATE_FIELDS = tuple(${JSON.stringify(contract.machine_state_fields)})\n` +
  `PROVIDER_ADAPTER_CAPABILITY_PROVIDER_FIELDS = tuple(${JSON.stringify(contract.provider_fields)})\n`;
const outputs = [[`${root}/worker/provider_adapter_capabilities_contract.js`, js],
  [`${root}/modal/provider_adapter_capabilities_contract.py`, py]];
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
  console.error("Generated provider adapter capabilities contract is stale. Run node scripts/generate_provider_adapter_capabilities.mjs.");
  process.exitCode = 1;
} else if (!check) console.log("Generated Worker and Modal provider adapter capabilities contract modules.");
