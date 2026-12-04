import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const contract = JSON.parse(readFileSync(`${root}/contracts/provider-adapter-plan.json`, "utf8"));
const fields = contract.fields;
if (contract.schema_version !== 2 || !Array.isArray(fields) || fields.length === 0 ||
    fields.some((field) => typeof field !== "string" || !/^[a-z][a-z0-9_]*$/.test(field)) ||
    new Set(fields).size !== fields.length || fields[0] !== "schema_version") {
  throw new Error("Provider adapter plan contract is malformed");
}

const js = `// Generated from contracts/provider-adapter-plan.json.\n` +
  `export const PROVIDER_ADAPTER_PLAN_SCHEMA_VERSION = ${contract.schema_version};\n` +
  `export const PROVIDER_ADAPTER_PLAN_FIELDS = Object.freeze(${JSON.stringify(fields)});\n`;
const py = `# Generated from contracts/provider-adapter-plan.json.\n` +
  `PROVIDER_ADAPTER_PLAN_SCHEMA_VERSION = ${contract.schema_version}\n` +
  `PROVIDER_ADAPTER_PLAN_FIELDS = tuple(${JSON.stringify(fields)})\n`;
const outputs = [[`${root}/worker/provider_adapter_plan_contract.js`, js],
  [`${root}/modal/provider_adapter_plan_contract.py`, py]];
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
  console.error("Generated provider adapter plan contract is stale. Run npm run generate:provider-adapter-plan-contract.");
  process.exitCode = 1;
} else if (!check) console.log("Generated Worker and Modal provider adapter plan contract modules.");
