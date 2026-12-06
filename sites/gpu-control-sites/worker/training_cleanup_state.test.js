import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { trainingCleanupState } from "./training_cleanup_state.js";

test("training cleanup aliases follow the shared cross-runtime cases", () => {
  const contract = JSON.parse(readFileSync(new URL("../contracts/training-cleanup-state-cases.json", import.meta.url),
    "utf8"));
  assert.equal(contract.schema_version, 1);
  for (const example of contract.cases) {
    assert.equal(trainingCleanupState(example.result), example.expected, example.name);
  }
});
