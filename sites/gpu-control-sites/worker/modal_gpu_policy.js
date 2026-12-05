import { MODAL_GPU_ACCOUNT_EVIDENCE_KEY, readModalGpuAccountEvidence } from "./modal_account_evidence.js";

const MODAL_GPU_ACCOUNT_EVIDENCE_GPU = "T4";
const MODAL_GPU_ACCOUNT_USAGE_LIMIT_USD = "30.00";

/** One fail-closed interpretation for the live Modal GPU workload gate. */
export function modalGpuWorkloadAdmissionEnabled(env) {
  return env?.MODAL_GPU_WORKLOAD_ADMISSION_ENABLED === "true";
}

/** Read the independent workspace gate for Modal GPU workloads. */
export async function readModalGpuWorkloadAdmission(db, env) {
  const environmentEnabled = modalGpuWorkloadAdmissionEnabled(env);
  if (!db || typeof db.prepare !== "function") {
    return { available: false, enabled: false, environment_enabled: environmentEnabled,
      workspace_enabled: false, blocker: "MODAL_GPU_WORKLOAD_ADMISSION_POLICY_UNAVAILABLE" };
  }
  try {
    const row = await db.prepare(`SELECT admission_enabled FROM modal_gpu_admission_policy
      WHERE scope='workspace'`).first();
    if (!row || ![0, 1].includes(row.admission_enabled)) throw new TypeError("invalid_modal_gpu_admission_policy");
    const workspaceEnabled = row.admission_enabled === 1;
    const enabled = environmentEnabled && workspaceEnabled;
    return { available: true, enabled, environment_enabled: environmentEnabled,
      workspace_enabled: workspaceEnabled,
      blocker: enabled ? null : "MODAL_GPU_WORKLOAD_ADMISSION_DISABLED" };
  } catch {
    return { available: false, enabled: false, environment_enabled: environmentEnabled,
      workspace_enabled: false, blocker: "MODAL_GPU_WORKLOAD_ADMISSION_POLICY_UNAVAILABLE" };
  }
}

/** Read the exact account evidence required by the fixed Modal GPU workload. */
export function readModalGpuProviderEvidence(env, now) {
  return readModalGpuAccountEvidence(env, {
    key: MODAL_GPU_ACCOUNT_EVIDENCE_KEY,
    gpu: MODAL_GPU_ACCOUNT_EVIDENCE_GPU,
    usageLimitUsd: MODAL_GPU_ACCOUNT_USAGE_LIMIT_USD,
    now,
  });
}
