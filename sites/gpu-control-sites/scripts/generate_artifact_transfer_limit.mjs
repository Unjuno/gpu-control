import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const contract = JSON.parse(readFileSync(`${root}/contracts/artifact-transfer-limit.json`, "utf8"));
if (Object.keys(contract).sort().join(",") !== "max_chunk_bytes,schema_version" ||
    contract.schema_version !== 1 || !Number.isSafeInteger(contract.max_chunk_bytes) ||
    contract.max_chunk_bytes < 1 || contract.max_chunk_bytes > 1024 * 1024) {
  throw new Error("Artifact transfer limit contract is malformed");
}

const name = "MAX_EXPERIMENT_ARTIFACT_CHUNK_BYTES";
const js = `// Generated from contracts/artifact-transfer-limit.json.\n` +
  `export const ${name} = ${contract.max_chunk_bytes};\n`;
const py = `# Generated from contracts/artifact-transfer-limit.json.\n` +
  `${name} = ${contract.max_chunk_bytes}\n`;
const outputs = [[`${root}/worker/artifact_transfer_limit.js`, js],
  [`${root}/modal/provider_runtime/artifact_transfer_limit.py`, py]];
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
  console.error("Generated artifact transfer limit is stale. Run node scripts/generate_artifact_transfer_limit.mjs.");
  process.exitCode = 1;
} else if (!check) console.log("Generated Worker and Modal artifact transfer limit modules.");
