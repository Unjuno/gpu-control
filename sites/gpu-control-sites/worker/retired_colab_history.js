import { canonicalJson } from "./canonical_json.js";
import { validateTrainingManifest } from "./training_contract.js";
import { isLowercaseHex } from "./hex.js";
import { RETIRED_COLAB_PROVIDER_ID, RETIRED_COLAB_WORKLOAD_ID } from "./retired_provider_policy.js";

// This identifier remains only to recognize existing D1 rows and their saved
// artifacts. It is not registered, advertised, prepared, or submitted.
export const GOOGLE_COLAB_WORKLOAD = RETIRED_COLAB_WORKLOAD_ID;

/** Decode only the result fields written by the retired flattened Colab envelope. */
export function decodeLegacyGoogleColabResult(saved, runId) {
  const machine = saved?.machine_state;
  if (!saved || saved.schema_version !== 2 || !machine || typeof machine !== "object" ||
      Array.isArray(machine) || machine.run_id !== runId || machine.provider !== RETIRED_COLAB_PROVIDER_ID ||
      machine.workload !== GOOGLE_COLAB_WORKLOAD ||
      !["succeeded", "failed", "cancelled", "uncertain"].includes(machine.state) ||
      !["confirmed", "unknown", "pending"].includes(machine.cleanup_state)) return null;
  const result = { state: machine.state };
  for (const key of ["repository", "source_sha", "runtime_spec", "cost_classification",
    "known_cost_usd", "max_cost_usd", "compute_units_verified", "positive_compute_units_verified",
    "gpu_evidence", "metrics", "exit_code", "error_code", "elapsed_seconds", "artifacts",
    "cleanup_state", "runtime_deleted", "network_egress", "private_data_allowed",
    "provider_credentials_allowed"]) {
    if (Object.hasOwn(machine, key)) result[key] = machine[key];
  }
  return result;
}

/** Validate the immutable shape of a historical Colab plan without executing it. */
export function validGoogleColabApprovedPlan(value) {
  if (!value || typeof value !== "object" || Array.isArray(value) || value.schema_version !== 2 ||
      value.workload !== GOOGLE_COLAB_WORKLOAD || value.provider !== RETIRED_COLAB_PROVIDER_ID ||
      typeof value.repository !== "string" || !/^[a-z0-9-]+\/[A-Za-z0-9_.-]+$/.test(value.repository) ||
      !isLowercaseHex(value.source_sha || "", 20) || value.manifest_path !== ".gpu-control/experiment.json" ||
      !isLowercaseHex(value.manifest_sha256 || "", 32) ||
      !isLowercaseHex(value.dependencies_lock_sha256 || "", 32) ||
      !validateTrainingManifest(value.manifest) || !value.manifest.outputs.includes("metrics.json") ||
      !value.manifest.outputs.some((path) => /(^|\/)(checkpoint|checkpoints)(\/|$)/i.test(path)) ||
      !value.manifest.gpu_profiles.includes(value.runtime_spec?.accelerator) ||
      !Number.isSafeInteger(value.runtime_seconds) || value.runtime_seconds < 1 ||
      value.runtime_seconds > 360 ||
      !value.runtime_spec || value.runtime_spec.variant !== "VARIANT_GPU" ||
      !["T4", "L4"].includes(value.runtime_spec.accelerator) || value.runtime_spec.shape !== "SHAPE_STANDARD" ||
      value.cost_classification !== "QUOTA_UNKNOWN" || value.known_cost_usd !== null || value.max_cost_usd !== null ||
      value.positive_compute_units_attestation_required !== true || value.positive_compute_units_verified !== false ||
      value.paid_fallback_allowed !== false || value.automatic_top_up_allowed !== false ||
      value.network_egress !== "unrestricted" || value.private_data_allowed !== false ||
      value.provider_credentials_allowed !== false || value.runtime_deletion_authorized_by_submit !== true) return false;
  return new TextEncoder().encode(canonicalJson(value)).byteLength <= 12 * 1024;
}
