import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const contract = JSON.parse(readFileSync(`${root}/contracts/provider-artifact-reference.json`, "utf8"));
const namespaceName = JSON.parse(readFileSync(`${root}/contracts/namespace-name.json`, "utf8"));
const hexBytes = (value) => Number.isSafeInteger(value) && value > 0 && value <= 4096;
const exactPattern = (body) => `^(?:${body})(?![\\s\\S])`;
const escapeRegex = (value) => value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
if (contract.schema_version !== 1 || !Array.isArray(contract.parameter_fields) ||
    contract.parameter_fields.join(",") !== "artifact_repo_id,artifact_revision,artifact_path,artifact_sha256" ||
    contract.artifact_id !== "orbitune-output.zip" || !hexBytes(contract.revision_hex_bytes) ||
    !hexBytes(contract.run_id_hex_bytes) || !hexBytes(contract.sha256_hex_bytes) ||
    contract.path_prefix !== "runs") {
  throw new Error("Provider artifact reference contract is malformed");
}
if (namespaceName.schema_version !== 1 || typeof namespaceName.body_pattern !== "string") {
  throw new Error("Namespace/name contract is malformed");
}
const patterns = {
  repository_id: `^(?:${namespaceName.body_pattern})(?![\\s\\S])`,
  revision: exactPattern(`[0-9a-f]{${contract.revision_hex_bytes * 2}}`),
  path: exactPattern(`${escapeRegex(contract.path_prefix)}/[0-9a-f]{${contract.run_id_hex_bytes * 2}}/${escapeRegex(contract.artifact_id)}`),
  sha256: exactPattern(`[0-9a-f]{${contract.sha256_hex_bytes * 2}}`),
};
for (const pattern of Object.values(patterns)) {
  try { new RegExp(pattern); } catch { throw new Error("Provider artifact reference pattern is malformed"); }
}

const js = `// Generated from contracts/provider-artifact-reference.json.\n` +
  `import { lowercaseHexFragment, lowercaseHexPattern } from "./hex.js";\n` +
  `export const PROVIDER_ARTIFACT_PARAMETER_FIELDS = Object.freeze(${JSON.stringify(contract.parameter_fields)});\n` +
  `export const PROVIDER_ARTIFACT_ID = ${JSON.stringify(contract.artifact_id)};\n` +
  `export const PROVIDER_ARTIFACT_PATH_PREFIX = ${JSON.stringify(contract.path_prefix)};\n` +
  `export const providerArtifactPath = (runId) => \`${contract.path_prefix}/\${runId}/\${PROVIDER_ARTIFACT_ID}\`;\n` +
  `export const PROVIDER_ARTIFACT_REPOSITORY_ID_PATTERN = ${JSON.stringify(patterns.repository_id)};\n` +
  `export const PROVIDER_ARTIFACT_REVISION_PATTERN = lowercaseHexPattern(${contract.revision_hex_bytes});\n` +
  `export const PROVIDER_ARTIFACT_PATH_PATTERN = ${JSON.stringify(`^${escapeRegex(contract.path_prefix)}/`)} + lowercaseHexFragment(${contract.run_id_hex_bytes}) + ${JSON.stringify(`/${escapeRegex(contract.artifact_id)}(?![\\s\\S])`)};\n` +
  `export const PROVIDER_ARTIFACT_SHA256_PATTERN = lowercaseHexPattern(${contract.sha256_hex_bytes});\n`;
const py = `# Generated from contracts/provider-artifact-reference.json.\n` +
  `PROVIDER_ARTIFACT_PARAMETER_FIELDS = tuple(${JSON.stringify(contract.parameter_fields)})\n` +
  `PROVIDER_ARTIFACT_ID = ${JSON.stringify(contract.artifact_id)}\n` +
  `PROVIDER_ARTIFACT_PATH_PREFIX = ${JSON.stringify(contract.path_prefix)}\n` +
  `def provider_artifact_path(run_id: str) -> str:\n    return f"{PROVIDER_ARTIFACT_PATH_PREFIX}/{run_id}/{PROVIDER_ARTIFACT_ID}"\n` +
  `PROVIDER_ARTIFACT_REPOSITORY_ID_PATTERN = ${JSON.stringify(patterns.repository_id)}\n` +
  `PROVIDER_ARTIFACT_REVISION_PATTERN = ${JSON.stringify(patterns.revision)}\n` +
  `PROVIDER_ARTIFACT_PATH_PATTERN = ${JSON.stringify(patterns.path)}\n` +
  `PROVIDER_ARTIFACT_SHA256_PATTERN = ${JSON.stringify(patterns.sha256)}\n`;
const parameterSchema = {
  type: "object",
  properties: {
    artifact_repo_id: { type: "string", pattern: patterns.repository_id },
    artifact_revision: { type: "string", pattern: patterns.revision },
    artifact_path: { type: "string", pattern: patterns.path },
    artifact_sha256: { type: "string", pattern: patterns.sha256 },
  },
  required: contract.parameter_fields,
  additionalProperties: false,
};
const replaceObjectValue = (source, key, value, after = 0) => {
  const keyStart = source.indexOf(`"${key}"`, after);
  if (keyStart < 0) throw new Error(`Could not find ${key} in generated workload config`);
  const colon = source.indexOf(":", keyStart);
  const start = source.indexOf("{", colon);
  if (colon < 0 || start < 0) throw new Error(`Malformed ${key} in generated workload config`);
  let depth = 0;
  let inString = false;
  let escaped = false;
  let end = -1;
  for (let index = start; index < source.length; index += 1) {
    const character = source[index];
    if (inString) {
      if (escaped) escaped = false;
      else if (character === "\\") escaped = true;
      else if (character === '"') inString = false;
      continue;
    }
    if (character === '"') inString = true;
    else if (character === "{") depth += 1;
    else if (character === "}" && --depth === 0) { end = index + 1; break; }
  }
  if (end < 0) throw new Error(`Unterminated ${key} in generated workload config`);
  const lineStart = source.lastIndexOf("\n", keyStart) + 1;
  const indent = source.slice(lineStart, keyStart).match(/^\s*/)?.[0] ?? "";
  const formatted = JSON.stringify(value, null, 2).split("\n")
    .map((line, index) => index === 0 ? line : `${indent}${line}`)
    .join("\n");
  return source.slice(0, start) + formatted + source.slice(end);
};
const updateLegacyWorkloadSchema = (relativePath) => {
  const path = `${root}/../../${relativePath}`;
  const source = readFileSync(path, "utf8");
  const artifactField = source.indexOf('"artifact_repo_id"');
  if (artifactField < 0) throw new Error(`Missing ZeroGPU artifact schema in ${relativePath}`);
  const schemaKey = source.lastIndexOf('"parameter_schema"', artifactField);
  const updated = replaceObjectValue(source, "parameter_schema", parameterSchema, schemaKey);
  return [path, updated];
};
const outputs = [[`${root}/worker/provider_artifact_contract.js`, js],
  [`${root}/modal/provider_runtime/artifact_contract.py`, py],
  updateLegacyWorkloadSchema("gateway/examples/kaggle-hf-workloads.template.json"),
  updateLegacyWorkloadSchema("gateway/deploy/workloads.json")];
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
  console.error("Generated provider artifact contract is stale. Run npm run generate:provider-artifact-contract.");
  process.exitCode = 1;
} else if (!check) console.log("Generated Worker, Modal, and Gateway artifact-reference contracts.");
