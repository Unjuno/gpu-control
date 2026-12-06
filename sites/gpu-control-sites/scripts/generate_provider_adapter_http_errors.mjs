import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const contract = JSON.parse(readFileSync(`${root}/contracts/provider-adapter-http-errors.json`, "utf8"));
const validCode = (code) => typeof code === "string" && /^[a-z][a-z0-9_]{0,63}$/.test(code);
if (contract.schema_version !== 1 || !Array.isArray(contract.errors) || contract.errors.length === 0) {
  throw new Error("Provider adapter HTTP error contract is malformed");
}
let previous = "";
for (const error of contract.errors) {
  if (!validCode(error.code) || error.code <= previous || !Array.isArray(error.statuses) ||
      error.statuses.length === 0 || new Set(error.statuses).size !== error.statuses.length ||
      error.statuses.some((status) => !Number.isInteger(status) || status < 400 || status > 599)) {
    throw new Error("Provider adapter HTTP error entries must be sorted, unique and valid");
  }
  previous = error.code;
}

const statusMap = Object.fromEntries(contract.errors.map(({ code, statuses }) => [code, statuses]));
const js = `// Generated from contracts/provider-adapter-http-errors.json.\n` +
  `export const PROVIDER_ADAPTER_HTTP_ERROR_STATUSES = Object.freeze(${JSON.stringify(statusMap)});\n`;
const py = `# Generated from contracts/provider-adapter-http-errors.json.\n` +
  `PROVIDER_ADAPTER_HTTP_ERROR_STATUSES = ${JSON.stringify(statusMap)}\n`;
const outputs = [[`${root}/worker/provider_adapter_http_errors.js`, js],
  [`${root}/modal/provider_adapter_http_errors.py`, py]];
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
  console.error("Generated provider adapter HTTP error contract is stale. Run npm run generate:provider-adapter-http-errors.");
  process.exitCode = 1;
} else if (!check) console.log("Generated Worker and Modal provider adapter HTTP error modules.");
