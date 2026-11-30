import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const contractPath = `${root}/modal/contracts/mcp-result-envelope.json`;
const contract = JSON.parse(readFileSync(contractPath, "utf8"));
if (!Number.isSafeInteger(contract.schema_version) || contract.schema_version < 1 ||
    !Array.isArray(contract.statuses) || contract.statuses.length === 0 ||
    !contract.statuses.every((status) => typeof status === "string" && /^[a-z][a-z_]*$/.test(status)) ||
    new Set(contract.statuses).size !== contract.statuses.length ||
    !Array.isArray(contract.required_fields) || contract.additional_properties !== true ||
    contract.output_schema?.properties?.schema_version?.const !== contract.schema_version ||
    JSON.stringify(contract.output_schema?.properties?.status?.enum) !== JSON.stringify(contract.statuses) ||
    JSON.stringify(contract.output_schema?.required) !== JSON.stringify(contract.required_fields) ||
    contract.output_schema?.additionalProperties !== contract.additional_properties) {
  throw new Error("MCP result envelope contract is malformed");
}

const js = `// Generated from modal/contracts/mcp-result-envelope.json by scripts/generate_mcp_result_contract.mjs.\n` +
  `export const MCP_RESULT_SCHEMA_VERSION = ${contract.schema_version};\n` +
  `export const MCP_RESULT_STATUSES = Object.freeze(${JSON.stringify(contract.statuses)});\n` +
  `export const MCP_RESULT_OUTPUT_SCHEMA = Object.freeze(${JSON.stringify(contract.output_schema)});\n`;
const py = `# Generated from contracts/mcp-result-envelope.json by scripts/generate_mcp_result_contract.mjs.\n` +
  `MCP_RESULT_SCHEMA_VERSION = ${contract.schema_version}\n` +
  `MCP_RESULT_STATUSES = tuple(${JSON.stringify(contract.statuses)})\n`;

const outputs = [
  [`${root}/worker/mcp_result_contract.js`, js],
  [`${root}/modal/mcp_result_contract.py`, py],
];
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
  console.error("Generated MCP result contract is stale. Run npm run generate:mcp-result-contract.");
  process.exitCode = 1;
} else if (!check) console.log("Generated Worker and Modal MCP result contract modules.");
