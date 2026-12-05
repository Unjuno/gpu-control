import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const contract = JSON.parse(readFileSync(`${root}/contracts/map-training-label.json`, "utf8"));
if (Object.keys(contract).sort().join(",") !== "body_pattern,schema_version" ||
    contract.schema_version !== 1 || typeof contract.body_pattern !== "string" ||
    contract.body_pattern.length > 128) {
  throw new Error("MAP training label contract is malformed");
}
const exactPattern = `^(?:${contract.body_pattern})(?![\\s\\S])`;
try { new RegExp(exactPattern); }
catch { throw new Error("MAP training label pattern is malformed"); }

const js = `// Generated from contracts/map-training-label.json.\n` +
  `export const MAP_TRAINING_LABEL_SCHEMA_PATTERN = ${JSON.stringify(exactPattern)};\n` +
  `const MAP_TRAINING_LABEL = new RegExp(MAP_TRAINING_LABEL_SCHEMA_PATTERN);\n` +
  `export function isMapTrainingLabel(value) { return typeof value === "string" && MAP_TRAINING_LABEL.test(value); }\n`;
const py = `# Generated from contracts/map-training-label.json.\n` +
  `import re\n\n` +
  `_MAP_TRAINING_LABEL = re.compile(${JSON.stringify(contract.body_pattern)})\n\n` +
  `def is_map_training_label(value: object) -> bool:\n` +
  `    return isinstance(value, str) and _MAP_TRAINING_LABEL.fullmatch(value) is not None\n`;
const outputs = [[`${root}/worker/map_training_label_contract.js`, js],
  [`${root}/modal/map_training_label_contract.py`, py]];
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
  console.error("Generated MAP training label contracts are stale. Run npm run generate:map-training-label.");
  process.exitCode = 1;
} else if (!check) console.log("Generated Worker and Modal MAP training label contracts.");
