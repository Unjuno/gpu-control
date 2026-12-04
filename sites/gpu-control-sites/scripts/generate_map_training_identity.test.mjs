import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));

test("MAP provider identity has one generated cross-runtime authority", async () => {
  const contract = JSON.parse(readFileSync(`${root}/contracts/map-training-identity.json`, "utf8"));
  const worker = await import(pathToFileURL(`${root}/worker/map_training_identity.js`));
  const python = readFileSync(`${root}/modal/map_training_identity.py`, "utf8");
  const configuration = readFileSync(`${root}/modal/map_training_configuration.py`, "utf8");
  const plan = readFileSync(`${root}/worker/map_training_plan.js`, "utf8");
  const pyString = (name) => python.match(new RegExp(`^${name} = "([^"]+)"$`, "m"))?.[1];

  assert.equal(worker.MAP_TRAINING_APP_NAME, contract.app_name);
  assert.equal(worker.MAP_TRAINING_FUNCTION_NAME, contract.training_function_name);
  assert.equal(worker.MAP_CHECKPOINT_READER_FUNCTION_NAME, contract.checkpoint_reader_function_name);
  assert.equal(worker.MAP_CORPUS_VOLUME_NAME, contract.corpus_volume_name);
  assert.equal(worker.MAP_CHECKPOINT_VOLUME_NAME, contract.checkpoint_volume_name);
  for (const name of ["MAP_TRAINING_APP_NAME", "MAP_TRAINING_FUNCTION_NAME",
    "MAP_CHECKPOINT_READER_FUNCTION_NAME", "MAP_CORPUS_VOLUME_NAME", "MAP_CHECKPOINT_VOLUME_NAME"]) {
    assert.equal(worker[name], pyString(name));
  }

  const resourceId = `${worker.MAP_TRAINING_APP_NAME}/${worker.MAP_TRAINING_FUNCTION_NAME}`;
  assert.equal(worker.MAP_TRAINING_PROVIDER_RESOURCE_ID, resourceId);
  assert.match(python, /^MAP_TRAINING_PROVIDER_RESOURCE_ID = f"\{MAP_TRAINING_APP_NAME\}\/\{MAP_TRAINING_FUNCTION_NAME\}"$/m);
  assert.match(configuration, /MAP_TRAINING_PROVIDER_RESOURCE_ID,/);
  assert.match(plan, /provider_resource_id: MAP_TRAINING_PROVIDER_RESOURCE_ID/);
  assert.doesNotMatch(plan, /gpu-control-map-training\/train_map/);
  assert.equal(resourceId, "gpu-control-map-training/train_map");
});
