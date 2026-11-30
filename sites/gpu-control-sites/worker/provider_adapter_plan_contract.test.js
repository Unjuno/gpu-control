import assert from "node:assert/strict";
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

test("Worker accepts exactly the generated provider adapter plan field set", () => {
  assert.deepEqual(Object.keys(plan).sort(), [...PROVIDER_ADAPTER_PLAN_FIELDS].sort());
  assert.equal(validGatewayApprovedPlan(plan), true);
  assert.equal(validGatewayApprovedPlan({ ...plan, unexpected: true }), false);
  const missing = { ...plan };
  delete missing.owner_binding_sha256;
  assert.equal(validGatewayApprovedPlan(missing), false);
});
