import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const contract = JSON.parse(readFileSync(`${root}/contracts/owner-training-readiness.json`, "utf8"));
if (Object.keys(contract).sort().join(",") !== "blockers,fields,schema_version" ||
    contract.schema_version !== 1 || !Array.isArray(contract.fields) ||
    contract.fields.length !== 6 || new Set(contract.fields).size !== contract.fields.length ||
    !Array.isArray(contract.blockers) || contract.blockers.length !== 3 ||
    new Set(contract.blockers).size !== contract.blockers.length ||
    !contract.fields.every((value) => typeof value === "string" && /^[a-z][a-z_]*$/.test(value)) ||
    !contract.blockers.every((value) => typeof value === "string" && /^[A-Z][A-Z_]*$/.test(value))) {
  throw new Error("Owner training readiness contract is malformed");
}
const js = `// Generated from contracts/owner-training-readiness.json.\n` +
  `export const OWNER_TRAINING_READINESS_SCHEMA_VERSION = ${contract.schema_version};\n` +
  `export const OWNER_TRAINING_READINESS_FIELDS = Object.freeze(${JSON.stringify(contract.fields)});\n` +
  `export const OWNER_TRAINING_READINESS_BLOCKERS = Object.freeze(${JSON.stringify(contract.blockers)});\n`;
const py = `# Generated from contracts/owner-training-readiness.json.\n` +
  `OWNER_TRAINING_READINESS_SCHEMA_VERSION = ${contract.schema_version}\n` +
  `OWNER_TRAINING_READINESS_FIELDS = tuple(${JSON.stringify(contract.fields)})\n` +
  `OWNER_TRAINING_READINESS_BLOCKERS = tuple(${JSON.stringify(contract.blockers)})\n`;
const outputs = [[`${root}/worker/owner_training_readiness_contract.js`, js],
  [`${root}/modal/owner_training_readiness_contract.py`, py]];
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
  console.error("Generated owner training readiness contract is stale. Run node scripts/generate_owner_training_readiness.mjs.");
  process.exitCode = 1;
} else if (!check) console.log("Generated Worker and Modal owner training readiness contract modules.");
