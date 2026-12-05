import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const repositoryRoot = fileURLToPath(new URL("../../../", import.meta.url));
const contractPath = `${root}/modal/contracts/mcp-result-envelope.json`;
const contract = JSON.parse(readFileSync(contractPath, "utf8"));
const schemaVersion = contract.properties?.schema_version?.const;
const statuses = contract.properties?.status?.enum;
const requiredFields = contract.required;
if (contract.type !== "object" || !Number.isSafeInteger(schemaVersion) || schemaVersion < 1 ||
    !Array.isArray(statuses) || statuses.length === 0 ||
    !statuses.every((status) => typeof status === "string" && /^[a-z][a-z_]*$/.test(status)) ||
    new Set(statuses).size !== statuses.length ||
    !Array.isArray(requiredFields) || contract.additionalProperties !== true) {
  throw new Error("MCP result envelope contract is malformed");
}

const js = `// Generated from modal/contracts/mcp-result-envelope.json by scripts/generate_mcp_result_contract.mjs.\n` +
  `export const MCP_RESULT_SCHEMA_VERSION = ${schemaVersion};\n` +
  `export const MCP_RESULT_STATUSES = Object.freeze(${JSON.stringify(statuses)});\n` +
  `export const MCP_RESULT_OUTPUT_SCHEMA = Object.freeze(${JSON.stringify(contract)});\n`;
const py = `# Generated from contracts/mcp-result-envelope.json by scripts/generate_mcp_result_contract.mjs.\n` +
  `MCP_RESULT_SCHEMA_VERSION = ${schemaVersion}\n` +
  `MCP_RESULT_STATUSES = tuple(${JSON.stringify(statuses)})\n`;
const gatewayPy = `# Generated from sites/gpu-control-sites/modal/contracts/mcp-result-envelope.json.\n` +
  `import json as _json\n\n` +
  `MCP_RESULT_OUTPUT_SCHEMA = _json.loads(${JSON.stringify(JSON.stringify(contract))})\n`;

const outputs = [
  [`${root}/worker/mcp_result_contract.js`, js],
  [`${root}/modal/mcp_result_contract.py`, py],
  [`${repositoryRoot}/gateway/gpu_gateway/mcp_result_contract.py`, gatewayPy],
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
} else if (!check) console.log("Generated Worker, Modal, and Gateway MCP result contract modules.");
