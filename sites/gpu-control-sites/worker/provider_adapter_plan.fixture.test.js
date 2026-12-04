import { WORKLOADS } from "./workload_registry.js";

export function providerAdapterTestPlan(profileName = "kaggle_training", overrides = {}) {
  const workload = WORKLOADS[profileName];
  const manifest = workload.adapter_manifest;
  const isPaid = manifest.provider === "modal_gpu";
  const parameters = profileName === "huggingface_evaluation" ? {
    artifact_repo_id: workload.artifact_repository,
    artifact_revision: "b".repeat(40),
    artifact_path: `runs/${"c".repeat(32)}/orbitune-output.zip`,
    artifact_sha256: "d".repeat(64),
  } : {};
  return {
    schema_version: 2,
    workload: workload.id,
    provider: manifest.provider,
    repository: workload.repository,
    source_sha: workload.source_sha,
    parameters,
    runtime_seconds: Math.min(300, workload.runtime_seconds),
    max_cost_usd: isPaid ? workload.cost_ceiling_usd : "0",
    known_cost_usd: isPaid ? null : "0",
    cost_classification: isPaid ? "PAID_BOUNDED" : "FREE_QUOTA",
    paid_fallback_allowed: false,
    image_digest: manifest.image_digest ?? null,
    provider_evidence: null,
    workload_manifest: manifest,
    owner_binding_sha256: "a".repeat(64),
    ...overrides,
  };
}
