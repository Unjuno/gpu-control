import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

/** Verify that R2 artifact access and transfer limits have canonical owners. */
export function checkWorkerArtifactArchitecture({ workerRoot, workerFiles }) {
  const runArtifactStorageOwner = join(workerRoot, "run_artifacts.js");
  const rawArtifactBucketAccess = workerFiles.filter((file) => file !== runArtifactStorageOwner &&
    readFileSync(file, "utf8").includes(".BUCKET"));
  assert.deepEqual(rawArtifactBucketAccess, [],
    "R2 binding capability checks and access must stay behind run_artifacts.js");

  const artifactTransferPolicy = join(workerRoot, "artifact_transfer_policy.js");
  const artifactChunkLiterals = /(?:24\s*\*\s*1024|24576)/;
  const artifactChunkConsumers = ["run_artifacts.js", "experiment_input_contract.js",
    "training_input_contract.js", "mcp_tool_contract.js"].map((name) => join(workerRoot, name));
  const duplicateArtifactChunkLimits = artifactChunkConsumers.filter((file) =>
    file !== artifactTransferPolicy && artifactChunkLiterals.test(readFileSync(file, "utf8")));
  assert.deepEqual(duplicateArtifactChunkLimits, [],
    "MCP artifact chunk limits must be imported from artifact_transfer_policy.js");

  const artifactStorageSources = workerFiles.filter((file) =>
    file !== join(workerRoot, "run_artifacts.js") && /\bBUCKET\.(?:get|put|delete)\s*\(/.test(readFileSync(file, "utf8")));
  assert.deepEqual(artifactStorageSources, [],
    "R2 run artifact reads, writes, and cleanup must stay inside run_artifacts.js");

}
