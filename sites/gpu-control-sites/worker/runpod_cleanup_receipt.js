import { isValidRunpodJobId } from "./runpod_identity.js";
const NO_JOB_TERMINATIONS = new Set(["not_submitted", "submit_rejected", "job_ttl_elapsed_after_ambiguous_submit"]);
const JOB_TERMINATIONS = new Set(["cancelled_or_terminal", "already_expired"]);
const TERMINAL_STATUSES = new Set(["COMPLETED", "FAILED", "TIMED_OUT", "CANCELLED"]);

function requireObservedAt(observedAt) {
  if (!Number.isSafeInteger(observedAt) || observedAt < 0) throw new Error("RUNPOD_CLEANUP_RECEIPT_INVALID");
}

function requireJobId(jobId) {
  if (!isValidRunpodJobId(jobId)) throw new Error("RUNPOD_CLEANUP_RECEIPT_INVALID");
}

function hasExactVariantFields(receipt, variantField) {
  const required = ["provider", "serverless_job_id", variantField, "observed_at"];
  const allowed = new Set([...required, "provider_managed"]);
  const keys = Object.keys(receipt);
  return required.every((field) => Object.hasOwn(receipt, field)) &&
    keys.length === required.length + (Object.hasOwn(receipt, "provider_managed") ? 1 : 0) &&
    keys.every((field) => allowed.has(field));
}

/** Validate current and historical RunPod cleanup receipt variants. */
export function isValidRunpodCleanupReceipt(receipt) {
  if (!receipt || typeof receipt !== "object" || Array.isArray(receipt) ||
      receipt.provider !== "runpod_gpu" ||
      (Object.hasOwn(receipt, "provider_managed") && receipt.provider_managed !== true) ||
      !Number.isSafeInteger(receipt.observed_at) || receipt.observed_at < 0) return false;

  if (Object.hasOwn(receipt, "termination")) {
    if (!hasExactVariantFields(receipt, "termination")) return false;
    if (NO_JOB_TERMINATIONS.has(receipt.termination)) return receipt.serverless_job_id === null;
    if (JOB_TERMINATIONS.has(receipt.termination)) {
      return receipt.provider_managed === true && isValidRunpodJobId(receipt.serverless_job_id);
    }
    return false;
  }
  if (Object.hasOwn(receipt, "provider_status")) {
    return hasExactVariantFields(receipt, "provider_status") &&
      receipt.provider_managed === true && isValidRunpodJobId(receipt.serverless_job_id) &&
      TERMINAL_STATUSES.has(receipt.provider_status);
  }
  return false;
}

function baseReceipt(serverlessJobId, observedAt, evidence) {
  requireObservedAt(observedAt);
  return { provider: "runpod_gpu", serverless_job_id: serverlessJobId, provider_managed: true,
    ...evidence, observed_at: observedAt };
}

export function runpodNoJobReceipt(termination, observedAt) {
  if (!NO_JOB_TERMINATIONS.has(termination)) throw new Error("RUNPOD_CLEANUP_RECEIPT_INVALID");
  return baseReceipt(null, observedAt, { termination });
}

export function runpodTerminationReceipt(serverlessJobId, termination, observedAt) {
  requireJobId(serverlessJobId);
  if (!JOB_TERMINATIONS.has(termination)) throw new Error("RUNPOD_CLEANUP_RECEIPT_INVALID");
  return baseReceipt(serverlessJobId, observedAt, { termination });
}

export function runpodManagedStatusReceipt(serverlessJobId, providerStatus, observedAt) {
  requireJobId(serverlessJobId);
  if (!TERMINAL_STATUSES.has(providerStatus)) throw new Error("RUNPOD_CLEANUP_RECEIPT_INVALID");
  return baseReceipt(serverlessJobId, observedAt, { provider_status: providerStatus });
}
