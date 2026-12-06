import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const contract = JSON.parse(readFileSync(`${root}/contracts/namespace-name.json`, "utf8"));
if (Object.keys(contract).sort().join(",") !== "body_pattern,schema_version" ||
    contract.schema_version !== 1 || typeof contract.body_pattern !== "string" ||
    contract.body_pattern.length > 256) {
  throw new Error("Namespace/name contract is malformed");
}
try { new RegExp(`^(?:${contract.body_pattern})(?![\\s\\S])`); }
catch { throw new Error("Namespace/name contract pattern is malformed"); }
const exactPattern = `^(?:${contract.body_pattern})(?![\\s\\S])`;
const schemaPattern = exactPattern;
const py = `# Generated from contracts/namespace-name.json.\n` +
  `NAMESPACE_NAME_PATTERN = ${JSON.stringify(contract.body_pattern)}\n` +
  `NAMESPACE_NAME_FIELD_PATTERN = ${JSON.stringify(`^(?:${contract.body_pattern})$`)}\n` +
  `NAMESPACE_NAME_SCHEMA_PATTERN = ${JSON.stringify(schemaPattern)}\n` +
  `import re\n\n_NAMESPACE_NAME_RE = re.compile(NAMESPACE_NAME_PATTERN)\n\n` +
  `def is_namespace_name(value: object) -> bool:\n    return isinstance(value, str) and _NAMESPACE_NAME_RE.fullmatch(value) is not None\n`;
const js = `// Generated from contracts/namespace-name.json.\n` +
  `export const NAMESPACE_NAME_SCHEMA_PATTERN = ${JSON.stringify(schemaPattern)};\n` +
  `export const NAMESPACE_NAME_PATTERN = ${JSON.stringify(exactPattern)};\n` +
  `const NAMESPACE_NAME_RE = new RegExp(NAMESPACE_NAME_PATTERN);\n` +
  `export function isNamespaceName(value) { return typeof value === "string" && NAMESPACE_NAME_RE.test(value); }\n`;
const outputs = [[`${root}/../../src/gpu_control/namespace_name.py`, py],
  [`${root}/worker/namespace_name.js`, js],
  [`${root}/modal/provider_runtime/namespace_name.py`, py]];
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
  console.error("Generated namespace/name contracts are stale. Run npm run generate:namespace-name.");
  process.exitCode = 1;
} else if (!check) console.log("Generated Python, Worker, and Modal namespace/name contracts.");
