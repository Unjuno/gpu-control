import { canonicalJson } from "./canonical_json.js";
import { deriveZeroGpuCompletionCapability } from "./provider_adapter_client.js";
import { encodeHex, isLowercaseHex, lowercaseHexFragment } from "./hex.js";

const RUN_ID = new RegExp(`^${lowercaseHexFragment(16)}$`);
const SHA256 = new RegExp(`^${lowercaseHexFragment(32)}$`);
const CAPABILITY = SHA256;
const REQUEST_ID = new RegExp(`^[A-Za-z0-9][A-Za-z0-9_-]{0,127}-${lowercaseHexFragment(6)}$`);
const MAX_RECEIPT_BYTES = 48 * 1024;

async function sha256(value) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return encodeHex(new Uint8Array(digest));
}

function sameHex(left, right) {
  if (typeof left !== "string" || typeof right !== "string" || left.length !== right.length) return false;
  let difference = 0;
  for (let index = 0; index < left.length; index++) difference |= left.charCodeAt(index) ^ right.charCodeAt(index);
  return difference === 0;
}

function validReceipt(value) {
  if (!value || typeof value !== "object" || Array.isArray(value) ||
      !("request_id" in value) || !("state" in value) ||
      Object.keys(value).some((key) => !["request_id", "state", "result"].includes(key)) ||
      typeof value.request_id !== "string" || !REQUEST_ID.test(value.request_id) ||
      !["succeeded", "failed"].includes(value.state) ||
      (value.state === "succeeded" && (!value.result || typeof value.result !== "object" || Array.isArray(value.result))) ||
      (value.state === "failed" && value.result !== undefined &&
        (!value.result || typeof value.result !== "object" || Array.isArray(value.result)))) return false;
  return true;
}

/** Bind one deterministic, short-lived callback capability to the submitted plan. */
export async function prepareZeroGpuCompletionCapability(env, owner, { runId, fingerprint, expiresAt }) {
  if (!RUN_ID.test(runId || "") || !SHA256.test(fingerprint || "") ||
      !Number.isSafeInteger(expiresAt)) throw new Error("ZERO_GPU_CAPABILITY_INVALID");
  const requestId = `${runId}-${fingerprint.slice(0, 12)}`;
  const capability = await deriveZeroGpuCompletionCapability(env, runId, fingerprint, requestId, expiresAt);
  const capabilityHash = await sha256(capability);
  await env.DB.prepare(`UPDATE gateway_delegated_plans
    SET zero_gpu_request_id=?, zero_gpu_capability_sha256=?, zero_gpu_capability_expires_at=?
    WHERE owner_id=? AND id=? AND fingerprint=? AND workload='orbitune-zero-gpu-eval-v1'
      AND state='submitted' AND zero_gpu_capability_sha256 IS NULL`)
    .bind(requestId, capabilityHash, expiresAt, owner, runId, fingerprint).run();
  const row = await env.DB.prepare(`SELECT zero_gpu_request_id, zero_gpu_capability_sha256,
      zero_gpu_capability_expires_at FROM gateway_delegated_plans
    WHERE owner_id=? AND id=? AND fingerprint=? AND workload='orbitune-zero-gpu-eval-v1'`)
    .bind(owner, runId, fingerprint).first();
  if (!row || row.zero_gpu_request_id !== requestId ||
      row.zero_gpu_capability_expires_at !== expiresAt || !sameHex(row.zero_gpu_capability_sha256, capabilityHash)) {
    throw new Error("ZERO_GPU_CAPABILITY_CONFLICT");
  }
  return { request_id: requestId, capability, expires_at: expiresAt };
}

/** Accept one short-lived, plan-bound completion receipt; never expose its bearer capability. */
export async function acceptZeroGpuCompletionReceipt(env, body, now = Math.floor(Date.now() / 1000)) {
  if (!body || typeof body !== "object" || Array.isArray(body) ||
      Object.keys(body).sort().join(",") !== "capability,expires_at,plan_fingerprint,receipt,run_id" ||
      !RUN_ID.test(body.run_id || "") || !CAPABILITY.test(body.capability || "") ||
      !SHA256.test(body.plan_fingerprint || "") || !Number.isSafeInteger(body.expires_at) ||
      !validReceipt(body.receipt) || !Number.isSafeInteger(now)) {
    return { status: 400, code: "INVALID_RECEIPT" };
  }
  const encoded = canonicalJson(body.receipt);
  if (new TextEncoder().encode(encoded).byteLength > MAX_RECEIPT_BYTES) {
    return { status: 413, code: "RECEIPT_TOO_LARGE" };
  }
  const expectedRequestId = `${body.run_id}-${body.plan_fingerprint.slice(0, 12)}`;
  if (body.receipt.request_id !== expectedRequestId || body.expires_at < now) {
    return { status: 404, code: "RECEIPT_NOT_ACCEPTED" };
  }
  const expectedCapability = await deriveZeroGpuCompletionCapability(env, body.run_id,
    body.plan_fingerprint, expectedRequestId, body.expires_at);
  if (!sameHex(expectedCapability, body.capability)) {
    return { status: 404, code: "RECEIPT_NOT_ACCEPTED" };
  }
  const capabilityHash = await sha256(body.capability);
  const row = await env.DB.prepare(`SELECT id, workload, state, fingerprint, zero_gpu_request_id,
      zero_gpu_capability_sha256, zero_gpu_capability_expires_at, zero_gpu_receipt_sha256,
      zero_gpu_receipt_json
    FROM gateway_delegated_plans WHERE id=?`).bind(body.run_id).first();
  if (!row || row.workload !== "orbitune-zero-gpu-eval-v1" || row.state !== "submitted" ||
      row.fingerprint !== body.plan_fingerprint ||
      row.zero_gpu_request_id !== expectedRequestId || row.zero_gpu_capability_expires_at !== body.expires_at ||
      !isLowercaseHex(row.zero_gpu_capability_sha256, 32) ||
      !Number.isSafeInteger(row.zero_gpu_capability_expires_at) || row.zero_gpu_capability_expires_at < now) {
    return { status: 404, code: "RECEIPT_NOT_ACCEPTED" };
  }
  if (!sameHex(capabilityHash, row.zero_gpu_capability_sha256)) {
    return { status: 404, code: "RECEIPT_NOT_ACCEPTED" };
  }
  const receiptHash = await sha256(encoded);
  if (row.zero_gpu_receipt_json !== null) {
    return sameHex(receiptHash, row.zero_gpu_receipt_sha256)
      ? { status: 204, code: "ALREADY_ACCEPTED" }
      : { status: 409, code: "RECEIPT_CONFLICT" };
  }
  const updated = await env.DB.prepare(`UPDATE gateway_delegated_plans
    SET zero_gpu_receipt_json=?, zero_gpu_receipt_sha256=?, zero_gpu_receipt_received_at=?, updated_at=?
    WHERE id=? AND workload=? AND state='submitted' AND fingerprint=?
      AND zero_gpu_request_id=? AND zero_gpu_capability_sha256=?
      AND zero_gpu_capability_expires_at>=? AND zero_gpu_receipt_json IS NULL`)
    .bind(encoded, receiptHash, now, now, row.id, row.workload, row.fingerprint,
      row.zero_gpu_request_id, row.zero_gpu_capability_sha256, now).run();
  if (updated?.meta?.changes === 1) return { status: 204, code: "ACCEPTED" };
  const latest = await env.DB.prepare(`SELECT zero_gpu_receipt_sha256 FROM gateway_delegated_plans
    WHERE id=?`).bind(row.id).first();
  return sameHex(receiptHash, latest?.zero_gpu_receipt_sha256)
    ? { status: 204, code: "ALREADY_ACCEPTED" }
    : { status: 409, code: "RECEIPT_CONFLICT" };
}

export const zeroGpuReceiptLimits = Object.freeze({ maxBodyBytes: MAX_RECEIPT_BYTES + 4096 });
