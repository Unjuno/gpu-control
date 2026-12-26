import { canonicalJson } from "./canonical_json.js";
import { validateTrainingManifest } from "./training_contract.js";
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
      !/^[0-9a-f]{40}$/.test(value.source_sha || "") || value.manifest_path !== ".gpu-control/experiment.json" ||
      !/^[0-9a-f]{64}$/.test(value.manifest_sha256 || "") ||
      !/^[0-9a-f]{64}$/.test(value.dependencies_lock_sha256 || "") ||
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

// One saved-state interpretation for list, status, and result. The historical
// envelope may be missing, incomplete, or for a different run. Never contact
// the provider to fill these gaps, and never return its private handle.
export function retiredColabSnapshot(runId, state, saved, submitted) {
  const decoded = decodeLegacyGoogleColabResult(saved, runId);
  const cleanup = !submitted && ["prepared", "expired", "cancelled"].includes(state)
    ? "not_required" : decoded?.state === state ? decoded.cleanup_state : "unknown";
  const available = ["succeeded", "failed", "cancelled"].includes(state) &&
    cleanup === "confirmed" && decoded?.state === state;
  return { cleanup_state: cleanup, result_available: available, result: available ? decoded : null };
}

export function readRetiredColabRun(plan, name, now = Math.floor(Date.now() / 1000)) {
  const state = plan.state === "prepared"
    ? (plan.cancelled_at ? "cancelled" : plan.expires_at < now ? "expired" : "prepared")
    : plan.provider_state || (plan.submit_attempted_at ? "uncertain" : "queued");
  let saved;
  try { saved = JSON.parse(plan.provider_response_json); } catch { /* no verifiable result */ }
  const { result, ...flags } = retiredColabSnapshot(plan.id, state, saved, plan.submit_attempted_at);
  const machine = { run_id: plan.id, state, provider: RETIRED_COLAB_PROVIDER_ID,
    workload: GOOGLE_COLAB_WORKLOAD, ...flags };
  const view = (status, summary, blocker = null) => ({
    schema_version: 2, status, human_summary: summary, machine_state: machine,
    next_allowed_actions: name === "experiment_status" && flags.result_available ? ["experiment_result"] : [],
    blocking_reason: blocker,
  });
  if (name !== "experiment_status" && name !== "experiment_result")
    return view("blocked", "この実行先は廃止済みです。過去の記録だけを参照できます。", "PROVIDER_RETIRED");
  if (name === "experiment_result") {
    if (!flags.result_available)
      return view("blocked", "保存済みの結果と資源解放を確認できません。再実行はしていません。",
        ["unknown", "pending"].includes(flags.cleanup_state) ? "CLEANUP_UNCONFIRMED" : "RESULT_NOT_READY");
    machine.result = result;
  }
  if (["uncertain", "running", "queued", "dispatching", "submitted"].includes(state))
    return view("pending", "保存時点の記録です。現在の状態は実行先で確認してください。",
      "PROVIDER_RETIRED_STATE_UNVERIFIABLE");
  return view("ok", "保管された実験記録を取得しました。実行先への接続は行っていません。");
}
