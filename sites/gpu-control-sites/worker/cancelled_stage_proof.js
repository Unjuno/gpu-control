import { canonicalJson } from "./canonical_json.js";

const OLD_RUN = "a99f535884854069b39b332e32290c0b";
const OLD_FINGERPRINT = "4bdf46d267e062c8020da4dccb048de9b0c30fc98a1d864ea9f4a63beeca10a4";
const LEGACY_ADAPTER_SHA = "cdfb08a5307449335a77a40ab79f6e1a11946cbe";

// Verify the domain-separated adapter attestation. The caller must obtain it
// directly from the authenticated adapter response, never from MCP arguments.
export async function recordCancelledStageAdmission(env, owner, runId, fingerprint, attestation, now) {
  const payload = attestation?.payload;
  if (!payload || attestation.key_id !== env.PROVIDER_ADAPTER_KEY_ID ||
      typeof attestation.signature !== "string" || !/^[a-f0-9]{64}$/.test(attestation.signature) ||
      Object.keys(payload).sort().join(",") !== "kind,legacy_adapter_sha,observed_at,owner,plan_fingerprint,run_id" ||
      payload.kind !== "cancelled_stage_no_gpu_v1" || payload.owner !== owner || payload.run_id !== runId ||
      runId !== OLD_RUN || fingerprint !== OLD_FINGERPRINT || payload.plan_fingerprint !== fingerprint ||
      payload.legacy_adapter_sha !== LEGACY_ADAPTER_SHA || !Number.isInteger(payload.observed_at) ||
      payload.observed_at > now || payload.observed_at < now - 30) return false;
  let bytes;
  try {
    if (typeof env.PROVIDER_ADAPTER_HMAC_KEY_B64 !== "string" || env.PROVIDER_ADAPTER_HMAC_KEY_B64.length > 8192 ||
        !/^[A-Za-z0-9+/]+={0,2}$/.test(env.PROVIDER_ADAPTER_HMAC_KEY_B64)) return false;
    const raw = atob(env.PROVIDER_ADAPTER_HMAC_KEY_B64);
    bytes = Uint8Array.from(raw, (ch) => ch.charCodeAt(0));
    if (bytes.length < 32 || bytes.length > 4096) return false;
    const key = await crypto.subtle.importKey("raw", bytes, {name:"HMAC",hash:"SHA-256"}, false, ["verify"]);
    const message = new TextEncoder().encode("gpu-control-cancelled-stage-v1\0" + canonicalJson(payload));
    const mac = Uint8Array.from(attestation.signature.match(/../g), (pair) => parseInt(pair, 16));
    if (!await crypto.subtle.verify("HMAC", key, mac, message)) return false;
  } catch { return false; }
  const saved = await env.DB.prepare(`INSERT OR IGNORE INTO training_cancelled_stage_admissions
      (owner_id,run_id,fingerprint,observed_at,recorded_at,attestation_json)
    SELECT owner_id,id,fingerprint,?,?,? FROM training_plans
    WHERE owner_id=? AND id=? AND fingerprint=?
      AND dispatch_claimed_at BETWEEN ?-3599 AND ? AND cancel_requested_at IS NOT NULL
      AND cancel_requested_at<=? AND dispatch_rejection IS NULL AND cleanup_confirmed_at IS NULL
      AND provider_result_json IS NULL
      AND json_extract(plan_json,'$.execution_kind')='owner_selected_python'`)
    .bind(payload.observed_at, now, JSON.stringify(attestation), owner, runId, fingerprint,
      now, now, payload.observed_at).run();
  return (saved?.meta?.changes ?? saved?.changes ?? 0) > 0;
}
