import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const contract = JSON.parse(readFileSync(`${root}/contracts/provider-artifact-reference.json`, "utf8"));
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
const patterns = {
  repository_id: contract.repository_id_pattern,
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
const outputs = [[`${root}/worker/provider_artifact_contract.js`, js],
  [`${root}/modal/provider_runtime/artifact_contract.py`, py]];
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
} else if (!check) console.log("Generated Worker and Modal provider-runtime artifact contract modules.");
