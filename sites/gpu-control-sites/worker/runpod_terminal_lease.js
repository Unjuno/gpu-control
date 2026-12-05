import { transitionProviderAccountLease } from "./provider_account_lease.js";
import { canonicalJson } from "./canonical_json.js";
import { sha256Hex } from "./sha256.js";
import { parseJsonText } from "./json_codec.js";
import { isValidRunpodJobId } from "./runpod_identity.js";
import { isValidRunpodCleanupReceipt } from "./runpod_cleanup_receipt.js";

function canonical(value) { return canonicalJson(value, "RUNPOD_PLAN_INVALID"); }
const INVALID_JOB_BINDING = Symbol("invalid RunPod cleanup receipt job binding");

export async function recordRunpodTerminal(env, { runId, owner, state, failureCode = null, result = null, receipt, now }) {
  await env.DB.prepare(`UPDATE runs SET state=?, provider_phase='terminal', failure_code=?, result_json=?,
      cleanup_state='confirmed', cleanup_receipt_json=?, updated_at=? WHERE id=? AND owner_id=?`)
    .bind(state, failureCode, result === null ? null : canonical(result), canonical(receipt), now, runId, owner).run();
}

export async function finalizeRunpodTerminalLease(env, { row, lease, terminal, receipt, evidenceType, now,
  providerJobId = row.provider_job_id }) {
  await recordRunpodTerminal(env, { runId: row.id, owner: row.owner_id, ...terminal, receipt, now });
  const evidenceSha256 = await sha256Hex(canonical(receipt));
  const cleanup = lease.state === "cleanup_pending" ? lease : await transitionProviderAccountLease(env.DB, {
    accountScopeSha256: lease.account_scope_sha256, leaseToken: lease.lease_token,
    generation: lease.generation, revision: lease.revision, toState: "cleanup_pending",
    providerJobId, evidenceType, evidenceSha256, now,
  });
  return transitionProviderAccountLease(env.DB, {
    accountScopeSha256: cleanup.account_scope_sha256, leaseToken: cleanup.lease_token,
    generation: cleanup.generation, revision: cleanup.revision, toState: "released",
    evidenceType: "pod_termination_confirmed", evidenceSha256, now,
  });
}

function expectedProviderJobId(row, lease, receipt) {
  const rowJobId = row.provider_job_id ?? null;
  const leaseJobId = lease.provider_job_id ?? null;
  const ttlRecoveryMarker = (lease.state === "cleanup_pending" || lease.state === "released") && rowJobId === null &&
    leaseJobId === `unknown-${row.id}` &&
    receipt.termination === "job_ttl_elapsed_after_ambiguous_submit" &&
    receipt.serverless_job_id === null;
  if (ttlRecoveryMarker) return null;
  if (rowJobId !== null && !isValidRunpodJobId(rowJobId)) return INVALID_JOB_BINDING;
  if (leaseJobId !== null && !isValidRunpodJobId(leaseJobId)) {
    return INVALID_JOB_BINDING;
  }
  if (rowJobId !== null && leaseJobId !== null && rowJobId !== leaseJobId) return INVALID_JOB_BINDING;
  return rowJobId ?? leaseJobId;
}

function cleanupReceipt(row, lease) {
  try {
    const receipt = parseJsonText(row.cleanup_receipt_json);
    if (!isValidRunpodCleanupReceipt(receipt)) return null;
    const expectedJobId = expectedProviderJobId(row, lease, receipt);
    return expectedJobId !== INVALID_JOB_BINDING && receipt.serverless_job_id === expectedJobId
      ? receipt : null;
  } catch { return null; }
}

export async function resumeRunpodTerminalLease(env, row, lease, accountScopeSha256, now) {
  const receipt = cleanupReceipt(row, lease);
  if (!receipt || row.cleanup_state !== "confirmed") throw new Error("RUNPOD_TERMINAL_CLEANUP_EVIDENCE_MISSING");
  if (lease.state === "released") return lease;
  const evidenceSha256 = await sha256Hex(row.cleanup_receipt_json);
  if (lease.state === "reserved" && receipt.termination === "not_submitted") {
    return transitionProviderAccountLease(env.DB, { accountScopeSha256, leaseToken: lease.lease_token,
      generation: lease.generation, revision: lease.revision, toState: "released",
      evidenceType: "provider_create_not_started", evidenceSha256, now });
  }
  if (lease.state === "submitting" && receipt.termination === "submit_rejected") {
    return transitionProviderAccountLease(env.DB, { accountScopeSha256, leaseToken: lease.lease_token,
      generation: lease.generation, revision: lease.revision, toState: "released",
      evidenceType: "provider_create_rejected", evidenceSha256, now });
  }

  let cleanup = lease;
  if (lease.state === "active") {
    const providerJobId = isValidRunpodJobId(row.provider_job_id) ? row.provider_job_id : lease.provider_job_id;
    if (!isValidRunpodJobId(providerJobId)) throw new Error("RUNPOD_TERMINAL_PROVIDER_JOB_ID_MISSING");
    cleanup = await transitionProviderAccountLease(env.DB, { accountScopeSha256,
      leaseToken: lease.lease_token, generation: lease.generation, revision: lease.revision,
      toState: "cleanup_pending", providerJobId, evidenceType: "cleanup_resume", evidenceSha256, now });
  } else if (lease.state === "uncertain" &&
      receipt.termination === "job_ttl_elapsed_after_ambiguous_submit" && receipt.serverless_job_id === null) {
    cleanup = await transitionProviderAccountLease(env.DB, { accountScopeSha256, leaseToken: lease.lease_token,
      generation: lease.generation, revision: lease.revision, toState: "cleanup_pending",
      providerJobId: `unknown-${row.id}`, evidenceType: "serverless_job_ttl_elapsed", evidenceSha256, now });
  }
  if (cleanup.state !== "cleanup_pending") throw new Error("RUNPOD_TERMINAL_LEASE_RECOVERY_UNSUPPORTED");
  return transitionProviderAccountLease(env.DB, { accountScopeSha256,
    leaseToken: cleanup.lease_token, generation: cleanup.generation, revision: cleanup.revision,
    toState: "released", evidenceType: "pod_termination_confirmed", evidenceSha256, now });
}
