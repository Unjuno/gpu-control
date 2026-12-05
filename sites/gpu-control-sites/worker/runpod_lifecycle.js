import { deriveProviderAccountScopeHash, transitionProviderAccountLease } from "./provider_account_lease.js";
import { verifyRunpodCompletion } from "./runpod_completion.js";
import { RunpodProviderError, RunpodV2Client, validateJobStatus, validateSubmittedJob } from "./runpod_provider.js";
import { openCompletionKey } from "./runpod_secret.js";
import { canonicalJson } from "./canonical_json.js";
import { sha256Hex } from "./sha256.js";
import { runpodManagedStatusReceipt, runpodNoJobReceipt, runpodTerminationReceipt } from "./runpod_cleanup_receipt.js";
import { finalizeRunpodTerminalLease, resumeRunpodTerminalLease } from "./runpod_terminal_lease.js";
import { runCleanupConfirmedAfterTerminal } from "./run_output_policy.js";
import { isValidRunpodJobId } from "./runpod_identity.js";
import { readRunpodCryptographicSettings } from "./runpod_configuration.js";

function canonical(value) { return canonicalJson(value, "RUNPOD_PLAN_INVALID"); }

function executionName(runId) { return `gpu-control-${runId.slice(0, 12)}`; }

async function currentLease(env, accountScopeSha256) {
  return env.DB.prepare(`SELECT provider, account_scope_sha256, generation, revision, lease_token, run_id,
      owner_id, plan_fingerprint, authorization_id, challenge_sha256, state, provider_job_id
    FROM provider_account_leases WHERE provider='runpod' AND account_scope_sha256=?`)
    .bind(accountScopeSha256).first();
}

async function cancelAndRelease(env, client, row, lease, terminal) {
  const now = Math.floor(Date.now() / 1000);
  let termination = "not_submitted";
  if (isValidRunpodJobId(row.provider_job_id)) {
    try { await client.cancelJob(row.provider_job_id, { runId: row.id, planFingerprint: row.fingerprint }); termination = "cancelled_or_terminal"; }
    catch (error) {
      if (!(error instanceof RunpodProviderError) || error.code !== "RUNPOD_NOT_FOUND") throw error;
      termination = "already_expired";
    }
  }
  const receipt = row.provider_job_id ? runpodTerminationReceipt(row.provider_job_id, termination, now) :
    runpodNoJobReceipt(termination, now);
  await finalizeRunpodTerminalLease(env, { row, lease, terminal, receipt, evidenceType: "cleanup_started", now });
}

async function releaseManagedTerminal(env, row, lease, terminal, providerStatus) {
  const now = Math.floor(Date.now() / 1000);
  const receipt = runpodManagedStatusReceipt(row.provider_job_id, providerStatus, now);
  await finalizeRunpodTerminalLease(env, { row, lease, terminal, receipt,
    evidenceType: "serverless_terminal_observed", now });
}

export async function synchronizeRunpodExperiment(env, owner, runId, { client = null, cancel = false, now: suppliedNow = null } = {}) {
  const row = await env.DB.prepare(`SELECT r.*, p.fingerprint, p.source_sha, p.image_digest, p.runtime_seconds, p.provider_plan_json
    FROM runs r JOIN plans p ON p.id=r.plan_id WHERE r.id=? AND r.owner_id=? AND p.provider='runpod_gpu'`)
    .bind(runId, owner).first();
  if (!row) return null;
  const cryptographicSettings = readRunpodCryptographicSettings(env);
  const accountScopeSha256 = await deriveProviderAccountScopeHash({ scopeId: cryptographicSettings.accountScopeId,
    hmacKeyB64: cryptographicSettings.accountScopeHmacKeyB64 });
  let lease = await currentLease(env, accountScopeSha256);
  if (!lease || lease.run_id !== runId) {
    // The account-wide lease is intentionally reused after cleanup. A later
    // run therefore replaces its run_id; that must not make an older,
    // already-terminal result unreadable. Only unfinished runs require the
    // current lease because only they may need provider reconciliation or
    // cleanup side effects.
    if (runCleanupConfirmedAfterTerminal(row) && row.cleanup_receipt_json) return row;
    throw new Error("RUNPOD_ACCOUNT_LEASE_MISSING");
  }
  if (!["queued", "running"].includes(row.state)) {
    if (runCleanupConfirmedAfterTerminal(row)) {
      await resumeRunpodTerminalLease(env, row, lease, accountScopeSha256,
        suppliedNow ?? Math.floor(Date.now() / 1000));
      return env.DB.prepare(`SELECT * FROM runs WHERE id=? AND owner_id=?`).bind(runId, owner).first();
    }
    return row;
  }
  if (lease.state === "active" && !isValidRunpodJobId(row.provider_job_id) &&
      isValidRunpodJobId(lease.provider_job_id)) {
    const recovered = await env.DB.prepare(`UPDATE runs SET provider_job_id=?, provider_phase='provisioning', updated_at=?
      WHERE id=? AND owner_id=? AND state='running' AND provider_job_id IS NULL RETURNING id`)
      .bind(lease.provider_job_id, Math.floor(Date.now() / 1000), runId, owner).first();
    if (!recovered) throw new Error("RUNPOD_PROVIDER_JOB_RECOVERY_FAILED");
    row.provider_job_id = lease.provider_job_id;
    row.provider_phase = "provisioning";
  }
  const provider = client ?? new RunpodV2Client(env, { owner });
  const now = suppliedNow ?? Math.floor(Date.now() / 1000);
  if (row.provider_phase === "uncertain") {
    let recovered = null;
    try {
      recovered = typeof provider.getSubmissionReceipt === "function"
        ? await provider.getSubmissionReceipt({ runId, planFingerprint: row.fingerprint }) : null;
    } catch {
      // Before the provider-enforced 300 second TTL, retain the uncertain
      // state: the original submit may have succeeded and must never be sent
      // twice. After that TTL, no submitted Serverless job can remain live, so
      // a missing relay receipt cannot prevent deterministic cleanup.
      if (now <= row.provider_started_at + 300) return row;
    }
    if (recovered !== null) {
      const receipt = validateSubmittedJob(recovered);
      lease = await transitionProviderAccountLease(env.DB, { accountScopeSha256,
        leaseToken: lease.lease_token, generation: lease.generation, revision: lease.revision,
        toState: "active", providerJobId: receipt.id, evidenceType: "recovered_provider_receipt",
        evidenceSha256: await sha256Hex(canonical(receipt)), now });
      const persisted = await env.DB.prepare(`UPDATE runs SET provider_job_id=?, provider_phase='provisioning', updated_at=?
        WHERE id=? AND owner_id=? AND state='running' AND provider_phase='uncertain' AND provider_job_id IS NULL RETURNING id`)
        .bind(receipt.id, now, runId, owner).first();
      if (!persisted) throw new Error("RUNPOD_PROVIDER_JOB_RECOVERY_FAILED");
      row.provider_job_id = receipt.id;
      row.provider_phase = "provisioning";
    } else if (now <= row.provider_started_at + 300) return row;
    else {
      const receipt = runpodNoJobReceipt("job_ttl_elapsed_after_ambiguous_submit", now);
      await finalizeRunpodTerminalLease(env, { row, lease,
        terminal: { state: "failed", failureCode: "RUNPOD_AMBIGUOUS_SUBMIT_TTL_ELAPSED" }, receipt,
        evidenceType: "serverless_job_ttl_elapsed", providerJobId: `unknown-${runId}`, now });
      return env.DB.prepare(`SELECT * FROM runs WHERE id=? AND owner_id=?`).bind(runId, owner).first();
    }
  }
  if (!isValidRunpodJobId(row.provider_job_id)) return row;
  const cancellationRequested = cancel || row.cancel_requested === 1;
  if (cancellationRequested || now > row.provider_started_at + row.runtime_seconds + 60) {
    await cancelAndRelease(env, provider, row, lease, { state: cancellationRequested ? "cancelled" : "failed",
      failureCode: cancellationRequested ? "CALLER_CANCELLED" : "RUNPOD_RUNTIME_EXCEEDED" });
    return env.DB.prepare(`SELECT * FROM runs WHERE id=? AND owner_id=?`).bind(runId, owner).first();
  }
  const observed = validateJobStatus(await provider.getJob(row.provider_job_id,
    { runId, planFingerprint: row.fingerprint }), row.provider_job_id);
  if (["IN_QUEUE", "IN_PROGRESS"].includes(observed.status)) {
    await env.DB.prepare(`UPDATE runs SET provider_phase=?, updated_at=? WHERE id=? AND owner_id=? AND state='running'`)
      .bind(observed.status === "IN_QUEUE" ? "provisioning" : "executing", now, runId, owner).run();
    return env.DB.prepare(`SELECT * FROM runs WHERE id=? AND owner_id=?`).bind(runId, owner).first();
  }
  if (observed.status !== "COMPLETED") {
    await releaseManagedTerminal(env, row, lease, { state: observed.status === "CANCELLED" ? "cancelled" : "failed",
      failureCode: `RUNPOD_${observed.status}` }, observed.status);
    return env.DB.prepare(`SELECT * FROM runs WHERE id=? AND owner_id=?`).bind(runId, owner).first();
  }
  const lines = Array.isArray(observed.output?.lines) && observed.output.lines.length <= 10 &&
    observed.output.lines.every((line) => typeof line === "string" && line.length <= 65536) ? observed.output.lines : null;
  if (!lines) {
    await releaseManagedTerminal(env, row, lease, { state: "failed", failureCode: "RUNPOD_OUTPUT_INVALID" }, observed.status);
    return env.DB.prepare(`SELECT * FROM runs WHERE id=? AND owner_id=?`).bind(runId, owner).first();
  }
  const key = await openCompletionKey({ stateEncryptionKeyB64: cryptographicSettings.stateEncryptionKeyB64,
    ivB64: row.completion_key_iv_b64, ciphertextB64: row.completion_key_ciphertext_b64,
    binding: { runId, ownerId: owner, planFingerprint: row.fingerprint, keyId: row.completion_key_id } });
  try {
    const verified = await verifyRunpodCompletion(lines, key, { keyId: row.completion_key_id, nonce: row.provider_nonce,
      planFingerprint: row.fingerprint, sourceSha: row.source_sha, imageDigest: row.image_digest,
      executionName: executionName(runId) });
    await releaseManagedTerminal(env, row, lease, { state: "succeeded", result: verified.result }, observed.status);
  } catch (error) {
    await releaseManagedTerminal(env, row, lease, { state: "failed",
      failureCode: error?.code || "RUNPOD_COMPLETION_INVALID" }, observed.status);
  } finally { key.fill(0); }
  return env.DB.prepare(`SELECT * FROM runs WHERE id=? AND owner_id=?`).bind(runId, owner).first();
}
