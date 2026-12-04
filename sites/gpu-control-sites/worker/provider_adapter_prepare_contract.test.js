import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { WORKLOADS } from "./workload_registry.js";
import { validGatewayPrepare } from "./experiment_input_contract.js";

const cases = JSON.parse(readFileSync(new URL("../contracts/provider-adapter-prepare-cases.json", import.meta.url), "utf8"));

function prepareArguments(profileName) {
  const workload = WORKLOADS[profileName];
  const parameters = profileName === "huggingface_evaluation" ? {
    artifact_repo_id: workload.artifact_repository,
    artifact_revision: "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    artifact_path: "runs/cccccccccccccccccccccccccccccccc/orbitune-output.zip",
    artifact_sha256: "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
  } : {};
  return {
    workload: workload.id,
    repository: workload.repository,
    commit: workload.source_sha,
    parameters,
    runtime_seconds: Math.min(30, workload.runtime_seconds),
    max_cost_usd: "0",
    idempotency_key: "shared-contract-case-01",
  };
}

test("Worker adapter prepare validation matches shared cross-runtime cases", () => {
  for (const item of cases) {
    const args = { ...prepareArguments(item.profile), ...item.overrides };
    assert.equal(validGatewayPrepare(args), item.valid, item.name);
  }
});
