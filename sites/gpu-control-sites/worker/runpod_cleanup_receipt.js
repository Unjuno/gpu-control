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
