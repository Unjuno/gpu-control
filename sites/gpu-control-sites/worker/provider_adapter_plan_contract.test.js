import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { validGatewayApprovedPlan } from "./experiment_input_contract.js";
import { PROVIDER_ADAPTER_PLAN_FIELDS, PROVIDER_ADAPTER_PLAN_SCHEMA_VERSION } from "./provider_adapter_plan_contract.js";
import { WORKLOADS } from "./workload_registry.js";

const workload = WORKLOADS.kaggle_training;
const plan = {
  schema_version: PROVIDER_ADAPTER_PLAN_SCHEMA_VERSION,
  workload: workload.id,
  provider: "kaggle",
  repository: workload.repository,
  source_sha: workload.source_sha,
  parameters: {},
  runtime_seconds: 60,
  max_cost_usd: "0",
  known_cost_usd: "0",
  cost_classification: "FREE_QUOTA",
  paid_fallback_allowed: false,
  image_digest: workload.adapter_manifest.image_digest,
  provider_evidence: null,
  workload_manifest: workload.adapter_manifest,
  owner_binding_sha256: "a".repeat(64),
};
const cases = JSON.parse(readFileSync(new URL("../contracts/provider-adapter-plan-cases.json", import.meta.url), "utf8"));

function mutatedPlan(mutations) {
  const value = structuredClone(plan);
  for (const mutation of mutations) {
    if (mutation.op === "add" || mutation.op === "set") value[mutation.field] = mutation.value;
    else if (mutation.op === "remove") delete value[mutation.field];
    else assert.fail(`unknown plan contract mutation: ${mutation.op}`);
  }
  return value;
}

test("Worker matches shared provider adapter plan conformance cases", () => {
  for (const item of cases) {
    const value = mutatedPlan(item.mutations);
    if (item.name === "exact version-2 plan shape")
      assert.deepEqual(Object.keys(value).sort(), [...PROVIDER_ADAPTER_PLAN_FIELDS].sort());
    assert.equal(validGatewayApprovedPlan(value), item.valid, item.name);
  }
});
