import { deriveProviderAccountScopeHash, reserveProviderAccountLease, transitionProviderAccountLease } from "./provider_account_lease.js";
import { RUNPOD_COST_CEILING_MICROUSD, validRunpodApprovedPlan } from "./runpod_plan.js";
import { RunpodProviderError, RunpodV2Client, validateSubmittedJob } from "./runpod_provider.js";
import { sealCompletionKey } from "./runpod_secret.js";
import { canonicalJson } from "./canonical_json.js";
import { sha256Hex } from "./sha256.js";
import { runpodAdmissionBlocker } from "./runpod_admission.js";
import { readRunpodConfiguration, readRunpodCryptographicSettings } from "./runpod_configuration.js";
import { releaseCancelledRunpodReservation } from "./provider_budget_policy.js";
import { secureRandomHex, secureRandomBytes } from "./secure_random.js";
import { runpodNoJobReceipt } from "./runpod_cleanup_receipt.js";
import { recordRunpodTerminal } from "./runpod_terminal_lease.js";
import { parseJsonTextOrNull } from "./json_codec.js";

function canonical(value) { return canonicalJson(value, "RUNPOD_PLAN_INVALID"); }

function toBase64(bytes) { let text = ""; for (const byte of bytes) text += String.fromCharCode(byte); return btoa(text); }

function parsePlan(row) { return parseJsonTextOrNull(row.provider_plan_json); }

async function planRow(env, owner, args) {
  return env.DB.prepare(`SELECT id, owner_id, fingerprint, workload, repository, source_sha, image_digest,
      runtime_seconds, state, expires_at, provider, provider_plan_json, provider_cost_ceiling_microusd
    FROM plans WHERE id=? AND owner_id=? AND fingerprint=?`).bind(args.run_id, owner, args.plan_fingerprint).first();
}

async function cancellationBeforeProviderStart(env, owner, runId) {
  const row = await env.DB.prepare(`SELECT id, state, failure_code, cleanup_state FROM runs WHERE id=? AND owner_id=?`)
    .bind(runId, owner).first();
  return row && row.state === "cancelled" && row.cleanup_state === "confirmed" &&
    ["caller_cancelled_before_submit", "caller_cancelled_before_start", "CALLER_CANCELLED"].includes(row.failure_code) ? row : null;
}

function cancelledBeforeProviderStartResult(row) {
  return { schema_version: 2, status: "blocked",
    human_summary: "RunPod plan was cancelled before provider submission; no Pod was created.",
    machine_state: { run_id: row.id, state: row.state, job_submitted: false,
      provider_resource_created: false, cleanup_state: row.cleanup_state },
    next_allowed_actions: ["experiment_status"], blocking_reason: "RUN_CANCELLED_BEFORE_PROVIDER_SUBMISSION" };
}

export async function submitRunpodExperiment(env, owner, args, { reserveBudget, client = null, now = null } = {}) {
  const timestamp = now ?? Math.floor(Date.now() / 1000);
  const row = await planRow(env, owner, args);
  const plan = row ? parsePlan(row) : null;
  if (!row || !["prepared", "queued"].includes(row.state) || row.expires_at < timestamp || row.provider !== "runpod_gpu" ||
      row.provider_cost_ceiling_microusd !== RUNPOD_COST_CEILING_MICROUSD || !validRunpodApprovedPlan(plan) ||
      canonical(plan) !== canonical(args.provider_approved_plan) || plan.owner_binding_sha256 !== await sha256Hex(owner)) {
    return { schema_version: 2, status: "blocked", human_summary: "Runpod plan mismatch or expired.",
      machine_state: { run_id: args.run_id, pod_started: false }, next_allowed_actions: [],
      blocking_reason: "APPROVED_PLAN_MISMATCH_OR_EXPIRED" };
  }
  const existing = await env.DB.prepare(`SELECT id, state, created_at FROM runs WHERE id=? AND owner_id=?`).bind(row.id, owner).first();
  if (existing) return { schema_version: 2, status: ["queued", "running"].includes(existing.state) ? "pending" : "ok",
    human_summary: "Existing idempotent Runpod run returned.", machine_state: existing,
    next_allowed_actions: ["experiment_status"], blocking_reason: null };
  const admissionBlocker = runpodAdmissionBlocker(env);
  if (admissionBlocker) return { schema_version: 2, status: "blocked",
    human_summary: admissionBlocker === "RUNPOD_LIVE_COMPLETION_TRANSPORT_UNVERIFIED"
      ? "Runpod completion transport is not verified; no Serverless job was submitted."
      : "Runpod admission is disabled; no Serverless job was submitted.",
    machine_state: { run_id: row.id, job_submitted: false }, next_allowed_actions: [],
    blocking_reason: admissionBlocker };
  if (typeof reserveBudget !== "function" || !await reserveBudget({ runId: row.id, provider: "runpod_gpu",
    requestedMicrousd: RUNPOD_COST_CEILING_MICROUSD, now: timestamp })) {
    return { schema_version: 2, status: "blocked", human_summary: "Runpod per-run budget unavailable; no Pod was created.",
      machine_state: { run_id: row.id, pod_started: false }, next_allowed_actions: [], blocking_reason: "PROVIDER_BUDGET_EXHAUSTED" };
  }
  const authorizationId = secureRandomHex(16);
  const challenge = await sha256Hex(canonical({ run_id: row.id, fingerprint: row.fingerprint, owner, plan }));
  await env.DB.batch([
    env.DB.prepare(`INSERT INTO human_authorizations
      (id, owner_id, plan_id, fingerprint, authorization_reference, authorized_at, expires_at, consumed_at, authorization_source)
      SELECT ?, owner_id, id, fingerprint, ?, ?, MIN(?, expires_at), ?, 'chatgpt_mcp_write_confirmation'
      FROM plans WHERE id=? AND owner_id=? AND fingerprint=? AND state='prepared' AND expires_at>=?
      ON CONFLICT(plan_id) DO NOTHING`).bind(authorizationId, `chatgpt-tool:${challenge.slice(0, 32)}`,
        timestamp, timestamp + 600, timestamp, row.id, owner, row.fingerprint, timestamp),
    env.DB.prepare(`UPDATE plans SET state='queued' WHERE id=? AND owner_id=? AND fingerprint=? AND state='prepared'`)
      .bind(row.id, owner, row.fingerprint),
    env.DB.prepare(`INSERT INTO runs (id, owner_id, plan_id, state, provider_phase, created_at, updated_at)
      SELECT id, owner_id, id, 'queued', 'not_started', ?, ? FROM plans WHERE id=? AND owner_id=? AND state='queued'`)
      .bind(timestamp, timestamp, row.id, owner),
  ]);
  const authorization = await env.DB.prepare(`SELECT id FROM human_authorizations WHERE plan_id=? AND owner_id=? AND fingerprint=? AND consumed_at=?`)
    .bind(row.id, owner, row.fingerprint, timestamp).first();
  if (!authorization) {
    const cancelled = await cancellationBeforeProviderStart(env, owner, row.id);
    if (cancelled) {
      await releaseCancelledRunpodReservation(env.DB, { runId: row.id, ownerId: owner });
      return cancelledBeforeProviderStartResult(cancelled);
    }
    throw new Error("RUNPOD_AUTHORIZATION_TRANSACTION_FAILED");
  }
  const queuedRun = await env.DB.prepare(`SELECT id, state, created_at FROM runs WHERE id=? AND owner_id=?`)
    .bind(row.id, owner).first();
  const cancelledQueueRun = await cancellationBeforeProviderStart(env, owner, row.id);
  if (cancelledQueueRun) {
    await releaseCancelledRunpodReservation(env.DB, { runId: row.id, ownerId: owner });
    return cancelledBeforeProviderStartResult(cancelledQueueRun);
  }
  if (!queuedRun || queuedRun.state !== "queued") {
    if (queuedRun) return { schema_version: 2, status: ["queued", "running"].includes(queuedRun.state) ? "pending" : "ok",
      human_summary: "Existing idempotent RunPod run returned.", machine_state: queuedRun,
      next_allowed_actions: ["experiment_status"], blocking_reason: null };
    throw new Error("RUNPOD_AUTHORIZATION_TRANSACTION_FAILED");
  }
  const cryptographicSettings = readRunpodCryptographicSettings(env);
  const accountScopeSha256 = await deriveProviderAccountScopeHash({ scopeId: cryptographicSettings.accountScopeId,
    hmacKeyB64: cryptographicSettings.accountScopeHmacKeyB64 });
  let lease;
  try {
    lease = await reserveProviderAccountLease(env.DB, { accountScopeSha256, runId: row.id, ownerId: owner,
      planId: row.id, planFingerprint: row.fingerprint, authorizationId: authorization.id,
      challengeSha256: challenge, now: timestamp });
  } catch (error) {
    const cancelled = await cancellationBeforeProviderStart(env, owner, row.id);
    if (cancelled) {
      await releaseCancelledRunpodReservation(env.DB, { runId: row.id, ownerId: owner });
      return cancelledBeforeProviderStartResult(cancelled);
    }
    throw error;
  }
  const provider = client ?? new RunpodV2Client(env, { owner });
  let completionKey; let keyId; let nonce; let currentOffer;
  try {
    completionKey = secureRandomBytes(32);
    keyId = secureRandomHex(16); nonce = secureRandomHex(32);
    const sealed = await sealCompletionKey({ stateEncryptionKeyB64: cryptographicSettings.stateEncryptionKeyB64,
      completionKeyBytes: completionKey, binding: { runId: row.id, ownerId: owner, planFingerprint: row.fingerprint, keyId } });
    const persisted = await env.DB.prepare(`UPDATE runs SET state='running', provider_phase='creating', provider_nonce=?, provider_started_at=?,
        completion_key_id=?, completion_key_iv_b64=?, completion_key_ciphertext_b64=?, lease_expires_at=?, updated_at=?
      WHERE id=? AND owner_id=? AND state='queued' AND cancel_requested=0 RETURNING id`).bind(nonce, timestamp, keyId, sealed.ivB64,
        sealed.ciphertextB64, timestamp + row.runtime_seconds + 300, timestamp, row.id, owner).first();
    if (!persisted) {
      const cancelled = await cancellationBeforeProviderStart(env, owner, row.id);
      if (cancelled) {
        completionKey.fill(0);
        await transitionProviderAccountLease(env.DB, { accountScopeSha256, leaseToken: lease.lease_token,
          generation: lease.generation, revision: lease.revision, toState: "released",
          evidenceType: "provider_create_not_started", evidenceSha256: await sha256Hex("caller_cancelled_before_start"), now: timestamp });
        await releaseCancelledRunpodReservation(env.DB, { runId: row.id, ownerId: owner });
        return cancelledBeforeProviderStartResult(cancelled);
      }
      throw new Error("RUNPOD_RUNTIME_STATE_PERSISTENCE_FAILED");
    }
    const configuration = readRunpodConfiguration(env);
    currentOffer = client === null ? {
      gpuId: configuration.gpuId,
      cloud: "SERVERLESS",
      dataCenterId: configuration.endpointId,
      hourlyPriceUsd: configuration.maximumHourlyPriceUsd,
      checkedAt: timestamp,
    } : await provider.getVerifiedOffer();
  } catch (error) {
    completionKey?.fill(0);
    const failureCode = error?.code || (error?.message === "RUNPOD_RUNTIME_STATE_PERSISTENCE_FAILED"
      ? error.message : "RUNPOD_PRECREATE_FAILED");
    await recordRunpodTerminal(env, { runId: row.id, owner, state: "failed", failureCode,
      receipt: runpodNoJobReceipt("not_submitted", timestamp), now: timestamp });
    await transitionProviderAccountLease(env.DB, { accountScopeSha256, leaseToken: lease.lease_token,
      generation: lease.generation, revision: lease.revision, toState: "released",
      evidenceType: "provider_create_not_started", evidenceSha256: await sha256Hex(failureCode), now: timestamp });
    return { schema_version: 2, status: "blocked", human_summary: "Runpod pre-submit checks failed; no Serverless job was submitted.",
      machine_state: { run_id: row.id, state: "failed", job_submitted: false }, next_allowed_actions: ["experiment_status"],
      blocking_reason: failureCode };
  }
  if (currentOffer.gpuId !== plan.gpu_id || currentOffer.cloud !== plan.cloud ||
      currentOffer.dataCenterId !== plan.data_center_id || currentOffer.hourlyPriceUsd.toFixed(6) !== plan.hourly_price_usd ||
      currentOffer.checkedAt > plan.pricing_valid_until) {
    completionKey.fill(0);
    await recordRunpodTerminal(env, { runId: row.id, owner, state: "failed", failureCode: "RUNPOD_PRICE_OR_CAPACITY_CHANGED",
      receipt: runpodNoJobReceipt("not_submitted", timestamp), now: timestamp });
    await transitionProviderAccountLease(env.DB, { accountScopeSha256, leaseToken: lease.lease_token, generation: lease.generation,
      revision: lease.revision, toState: "released", evidenceType: "provider_create_not_started", evidenceSha256: challenge, now: timestamp });
    return { schema_version: 2, status: "blocked", human_summary: "Runpod endpoint or price changed; no Serverless job was submitted.",
      machine_state: { run_id: row.id, state: "failed", job_submitted: false }, next_allowed_actions: ["experiment_status"],
      blocking_reason: "RUNPOD_PRICE_OR_CAPACITY_CHANGED" };
  }
  const submitClaim = await env.DB.prepare(`UPDATE runs SET provider_phase='creating', updated_at=?
    WHERE id=? AND owner_id=? AND state='running' AND provider_phase='creating'
      AND cancel_requested=0 AND provider_job_id IS NULL RETURNING id`)
    .bind(timestamp, row.id, owner).first();
  if (!submitClaim) {
    const current = await env.DB.prepare(`SELECT id, state, cancel_requested FROM runs WHERE id=? AND owner_id=?`)
      .bind(row.id, owner).first();
    if (current?.state === "running" && current.cancel_requested === 1) {
      completionKey.fill(0);
      const receipt = runpodNoJobReceipt("not_submitted", timestamp);
      await recordRunpodTerminal(env, { runId: row.id, owner, state: "cancelled", failureCode: "CALLER_CANCELLED",
        receipt, now: timestamp });
      await transitionProviderAccountLease(env.DB, { accountScopeSha256, leaseToken: lease.lease_token,
        generation: lease.generation, revision: lease.revision, toState: "released",
        evidenceType: "provider_create_not_started", evidenceSha256: await sha256Hex(canonical(receipt)), now: timestamp });
      await releaseCancelledRunpodReservation(env.DB, { runId: row.id, ownerId: owner });
      const cancelled = await cancellationBeforeProviderStart(env, owner, row.id);
      return cancelledBeforeProviderStartResult(cancelled);
    }
    throw new Error("RUNPOD_SUBMISSION_CLAIM_FAILED");
  }
  lease = await transitionProviderAccountLease(env.DB, { accountScopeSha256, leaseToken: lease.lease_token,
    generation: lease.generation, revision: lease.revision, toState: "submitting", evidenceType: "provider_create_intent",
    evidenceSha256: challenge, now: timestamp });
  try {
    const created = await provider.submitJob({ runId: row.id, planFingerprint: row.fingerprint, nonce,
      completionKeyB64: toBase64(completionKey), completionKeyId: keyId, sourceSha: row.source_sha });
    const receipt = validateSubmittedJob(created);
    lease = await transitionProviderAccountLease(env.DB, { accountScopeSha256, leaseToken: lease.lease_token,
      generation: lease.generation, revision: lease.revision, toState: "active", providerJobId: receipt.id,
      evidenceType: "validated_provider_receipt", evidenceSha256: await sha256Hex(canonical(receipt)), now: timestamp });
    const persisted = await env.DB.prepare(`UPDATE runs SET provider_job_id=?, provider_phase='provisioning', updated_at=?
      WHERE id=? AND owner_id=? AND state='running' AND provider_job_id IS NULL RETURNING id`)
      .bind(receipt.id, timestamp, row.id, owner).first();
    if (!persisted) throw new Error("RUNPOD_PROVIDER_JOB_PERSISTENCE_FAILED");
  } catch (error) {
    const definitive = error instanceof RunpodProviderError && Number.isInteger(error.status) && error.status >= 400 && error.status < 500 && error.status !== 429;
    if (definitive) {
      await recordRunpodTerminal(env, { runId: row.id, owner, state: "failed", failureCode: error.code,
        receipt: runpodNoJobReceipt("submit_rejected", timestamp), now: timestamp });
      await transitionProviderAccountLease(env.DB, { accountScopeSha256, leaseToken: lease.lease_token, generation: lease.generation,
        revision: lease.revision, toState: "released", evidenceType: "provider_create_rejected", evidenceSha256: await sha256Hex(error.code), now: timestamp });
    } else if (lease.state !== "active") {
      await transitionProviderAccountLease(env.DB, { accountScopeSha256, leaseToken: lease.lease_token, generation: lease.generation,
        revision: lease.revision, toState: "uncertain", evidenceType: "ambiguous_create_outcome", evidenceSha256: challenge, now: timestamp });
    }
    await env.DB.prepare(`UPDATE runs SET provider_phase='uncertain', updated_at=? WHERE id=? AND owner_id=? AND state='running'`)
      .bind(timestamp, row.id, owner).run();
  } finally { completionKey.fill(0); }
  const run = await env.DB.prepare(`SELECT id, state, provider_phase, provider_job_id, cleanup_state FROM runs WHERE id=? AND owner_id=?`)
    .bind(row.id, owner).first();
  return { schema_version: 2, status: run.state === "running" ? "pending" : "ok", human_summary: "Runpod submission recorded.",
    machine_state: run, next_allowed_actions: ["experiment_status", ...(run.state === "running" ? ["experiment_cancel"] : [])], blocking_reason: null };
}
