import {largeRunpodInputs} from './owner_runpod_input_limits.js';
import { openCompletionKey, sealCompletionKey } from './runpod_secret.js';

const HEX32=/^[a-f0-9]{32}$/;
const HEX64=/^[a-f0-9]{64}$/;

/** Persist a per-run secret only for an existing, unclaimed worker binding.
 * Called by trusted dispatch code before a provider request, never by MCP. */
export async function storeOwnerRunpodClaimCredential(db, value) {
  const { owner, runId, planFingerprint, workerFingerprint, ownerBindingSha256,
    keyId, keyBytes, stateKey, now, expiresAt } = value || {};
  if (typeof owner !== 'string' || !owner || owner.length > 256 || !HEX32.test(runId) ||
      !HEX64.test(planFingerprint) || !HEX64.test(workerFingerprint) || !HEX64.test(ownerBindingSha256) ||
      !HEX32.test(keyId) || !(keyBytes instanceof Uint8Array) || keyBytes.length !== 32 ||
      !Number.isSafeInteger(now) || !Number.isSafeInteger(expiresAt) || now < 0 ||
      expiresAt <= now || expiresAt > now + 4860) throw new Error('RUNPOD_CLAIM_CREDENTIAL_INVALID');
  const binding={runId,ownerId:owner,planFingerprint,keyId};
  const sealed=await sealCompletionKey({stateEncryptionKeyB64:stateKey,completionKeyBytes:keyBytes,binding,purpose:'owner-claim'});
  const result=await db.prepare(`INSERT INTO owner_runpod_claim_credentials
    (plan_id,owner_id,plan_fingerprint,key_id,iv_b64,ciphertext_b64,expires_at)
    SELECT c.plan_id,c.owner_id,c.plan_fingerprint,?,?,?,? FROM owner_runpod_execution_claims c
    JOIN training_plans p ON p.id=c.plan_id AND p.owner_id=c.owner_id AND p.fingerprint=c.plan_fingerprint
    WHERE c.plan_id=? AND c.owner_id=? AND c.plan_fingerprint=? AND c.worker_fingerprint=?
      AND c.owner_binding_sha256=? AND c.claimed_at IS NULL AND p.cancelled_at IS NULL
      AND p.cancel_requested_at IS NULL AND p.dispatch_rejection IS NULL AND p.cleanup_confirmed_at IS NULL
      AND p.provider_result_json IS NULL
      AND json_type(p.plan_json,'$.runtime_seconds')='integer'
      AND json_extract(p.plan_json,'$.runtime_seconds') BETWEEN 1 AND 3000
      AND ?<=p.dispatch_claimed_at+1800+json_extract(p.plan_json,'$.runtime_seconds')+60
    ON CONFLICT(plan_id) DO NOTHING RETURNING plan_id`).bind(keyId,sealed.ivB64,sealed.ciphertextB64,expiresAt,
      runId,owner,planFingerprint,workerFingerprint,ownerBindingSha256,expiresAt).first();
  return Boolean(result);
}

/** Retrieve the server-bound owner and key; caller must clear the returned key. */
export async function loadOwnerRunpodClaimCredential(db, runId, stateKey, now, { claimed = false } = {}) {
  if (!HEX32.test(runId) || !Number.isSafeInteger(now) || now < 0) return null;
  const row=await db.prepare(`SELECT c.owner_id,c.plan_fingerprint,k.key_id,k.iv_b64,k.ciphertext_b64,k.expires_at,p.plan_json
    FROM owner_runpod_execution_claims c JOIN owner_runpod_claim_credentials k
      ON k.plan_id=c.plan_id AND k.owner_id=c.owner_id AND k.plan_fingerprint=c.plan_fingerprint
    JOIN training_plans p ON p.id=c.plan_id AND p.owner_id=c.owner_id AND p.fingerprint=c.plan_fingerprint
    WHERE c.plan_id=? AND ${claimed ? 'c.claimed_at IS NOT NULL' : 'c.claimed_at IS NULL'} AND k.expires_at>? AND p.cancelled_at IS NULL
      AND p.cancel_requested_at IS NULL AND p.dispatch_rejection IS NULL AND p.cleanup_confirmed_at IS NULL
      AND p.provider_result_json IS NULL`).bind(runId,now).first();
  if (!row) return null;
  const large=largeRunpodInputs(JSON.parse(row.plan_json));
  const key=await openCompletionKey({stateEncryptionKeyB64:stateKey,ivB64:row.iv_b64,ciphertextB64:row.ciphertext_b64,
    binding:{runId,ownerId:row.owner_id,planFingerprint:row.plan_fingerprint,keyId:row.key_id},purpose:'owner-claim'});
  return {owner:row.owner_id,planFingerprint:row.plan_fingerprint,key,expiresAt:row.expires_at,...(large ? {largeInputs:true} : {})};
}

/** Control polling must still authenticate after the owner requests cancel. */
export async function loadOwnerRunpodControlCredential(db,runId,stateKey,now) {
  if (!HEX32.test(runId) || !Number.isSafeInteger(now) || now<0) return null;
  const row=await db.prepare(`SELECT c.owner_id,c.plan_fingerprint,k.key_id,k.iv_b64,k.ciphertext_b64,k.expires_at
    FROM owner_runpod_execution_claims c JOIN owner_runpod_claim_credentials k
      ON k.plan_id=c.plan_id AND k.owner_id=c.owner_id AND k.plan_fingerprint=c.plan_fingerprint
    JOIN training_plans p ON p.id=c.plan_id AND p.owner_id=c.owner_id AND p.fingerprint=c.plan_fingerprint
    WHERE c.plan_id=? AND c.claimed_at IS NOT NULL AND k.expires_at>?`).bind(runId,now).first();
  if (!row) return null;
  const key=await openCompletionKey({stateEncryptionKeyB64:stateKey,ivB64:row.iv_b64,ciphertextB64:row.ciphertext_b64,
    binding:{runId,ownerId:row.owner_id,planFingerprint:row.plan_fingerprint,keyId:row.key_id},purpose:'owner-claim'});
  return {owner:row.owner_id,planFingerprint:row.plan_fingerprint,key};
}
