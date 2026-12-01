import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { WORKLOADS } from "../worker/workload_registry.js";

const sourceRegistry = JSON.parse(await readFile(
  new URL("../workloads/registry.json", import.meta.url), "utf8",
));

test("Orbitune source identity is normalized from one registry entry", () => {
  assert.equal(sourceRegistry.schema_version, 2);
  const source = sourceRegistry.sources.orbitune;
  assert.deepEqual(Object.keys(source).sort(), ["commit_sha", "repository"]);
  assert.match(source.repository, /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/);
  assert.match(source.commit_sha, /^[0-9a-f]{40}$/);

  for (const key of ["kaggle_training", "huggingface_evaluation"]) {
    const definition = sourceRegistry.workloads[key];
    const contract = WORKLOADS[key];
    assert.equal(definition.source_id, "orbitune");
    assert.equal("repository" in definition, false);
    assert.equal("source_sha" in definition, false);
    assert.equal("source_id" in contract, false);
    assert.equal(contract.repository, source.repository);
    assert.equal(contract.source_sha, source.commit_sha);
    assert.equal(contract.adapter_manifest.source_repository, source.repository);
    assert.equal(contract.adapter_manifest.source_sha, source.commit_sha);
  }
});

test("RunPod relay endpoint identity comes from the registered canary workload", () => {
  const definition = sourceRegistry.workloads.runpod_canary;
  const registered = WORKLOADS.runpod_canary;
  assert.equal(definition.id, "runpod-gpu-canary-v1");
  assert.equal(definition.provider_resource_id, "wwlos460xbfw5q");
  assert.equal(registered.provider_resource_id, definition.provider_resource_id);
});
