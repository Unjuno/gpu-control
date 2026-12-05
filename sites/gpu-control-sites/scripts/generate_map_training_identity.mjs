import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const identity = JSON.parse(readFileSync(`${root}/contracts/map-training-identity.json`, "utf8"));
const fields = ["app_name", "training_function_name", "checkpoint_reader_function_name",
  "corpus_volume_name", "checkpoint_volume_name"];
if (Object.keys(identity).sort().join(",") !== [...fields].sort().join(",") ||
    fields.some((field) => typeof identity[field] !== "string" || !/^[a-z][a-z0-9_-]{0,127}$/.test(identity[field]))) {
  throw new Error("MAP training identity contract is malformed");
}

const jsNames = {
  app_name: "MAP_TRAINING_APP_NAME",
  training_function_name: "MAP_TRAINING_FUNCTION_NAME",
  checkpoint_reader_function_name: "MAP_CHECKPOINT_READER_FUNCTION_NAME",
  corpus_volume_name: "MAP_CORPUS_VOLUME_NAME",
  checkpoint_volume_name: "MAP_CHECKPOINT_VOLUME_NAME",
};
const pyNames = {
  app_name: "MAP_TRAINING_APP_NAME",
  training_function_name: "MAP_TRAINING_FUNCTION_NAME",
  checkpoint_reader_function_name: "MAP_CHECKPOINT_READER_FUNCTION_NAME",
  corpus_volume_name: "MAP_CORPUS_VOLUME_NAME",
  checkpoint_volume_name: "MAP_CHECKPOINT_VOLUME_NAME",
};
const js = `// Generated from contracts/map-training-identity.json.\n` +
  fields.map((field) => `export const ${jsNames[field]} = ${JSON.stringify(identity[field])};`).join("\n") + "\n" +
  "export const MAP_TRAINING_PROVIDER_RESOURCE_ID = `${MAP_TRAINING_APP_NAME}/${MAP_TRAINING_FUNCTION_NAME}`;\n";
const py = `# Generated from contracts/map-training-identity.json.\n` +
  fields.map((field) => `${pyNames[field]} = ${JSON.stringify(identity[field])}`).join("\n") + "\n" +
  "MAP_TRAINING_PROVIDER_RESOURCE_ID = f\"{MAP_TRAINING_APP_NAME}/{MAP_TRAINING_FUNCTION_NAME}\"\n";
const outputs = [[`${root}/worker/map_training_identity.js`, js],
  [`${root}/modal/map_training_identity.py`, py]];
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
  console.error("Generated MAP training identity modules are stale. Run npm run generate:map-training-identity.");
  process.exitCode = 1;
} else if (!check) console.log("Generated Worker and Modal MAP training identity modules.");
