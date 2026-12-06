import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { isMapTrainingLabel, MAP_TRAINING_LABEL_SCHEMA_PATTERN } from "../worker/map_training_label_contract.js";

const root = fileURLToPath(new URL("../", import.meta.url));

test("MAP dataset and run-name labels use the generated exact-value grammar", () => {
  for (const value of ["a", "papers", "map44m-run_2", "x".repeat(64)]) {
    assert.equal(isMapTrainingLabel(value), true);
  }
  for (const value of [null, "", "_papers", "-run", "../papers", "has space", "x".repeat(65), "papers\n"]) {
    assert.equal(isMapTrainingLabel(value), false);
  }
  assert.equal(MAP_TRAINING_LABEL_SCHEMA_PATTERN.endsWith("(?![\\s\\S])"), true);
  const generatedPython = readFileSync(`${root}/modal/map_training_label_contract.py`, "utf8");
  assert.match(generatedPython, /_MAP_TRAINING_LABEL\.fullmatch\(value\)/);
});
