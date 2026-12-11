import { sha256Hex } from '../worker/sha256.js';
import { loadOwnerKaggleChunkContext, loadOwnerKagglePartialCheckpointContext } from '../worker/owner_kaggle_receipt.js';
import { KAGGLE_CACHE_LAYOUT } from './kaggle_artifact_cache.js';

const HEX32 = /^[a-f0-9]{32}$/, HEX64 = /^[a-f0-9]{64}$/;
const DAY_SECONDS = 86400, MAX_WORKSPACE_BYTES = 10 * 1024 ** 3;

/** The public entry derives time, workspace cap and the artifact descriptor server-side. */
export async function reserveVerifiedKaggleCache(env, owner, runId, selection, { partial = false, expectedBinding = null } = {}) {
  if (typeof partial !== 'boolean' || partial && selection !== 'checkpoint') throw new Error('CACHE_RESERVATION_INVALID');
  if (!env || typeof env.KAGGLE_CACHE_MAX_BYTES !== 'string' ||
      !/^[1-9][0-9]{0,10}$/.test(env.KAGGLE_CACHE_MAX_BYTES)) throw new Error('CACHE_RESERVATION_INVALID');
  const maxBytes = Number(env.KAGGLE_CACHE_MAX_BYTES);
  if (!Number.isSafeInteger(maxBytes) || maxBytes > MAX_WORKSPACE_BYTES) throw new Error('CACHE_RESERVATION_INVALID');
  const now = Math.floor(Date.now() / 1000);
  const context = partial ? await loadOwnerKagglePartialCheckpointContext(env.DB, owner, runId, now)
    : await loadOwnerKaggleChunkContext(env.DB, owner, runId, selection, now);
  return reserveKaggleCache(env.DB, context, { now, maxBytes, partial, expectedBinding });
}

/** Context must come from the verified owner-bound Kaggle result reader. */
async function reserveKaggleCache(db, context, { now, maxBytes, partial, expectedBinding }) {
  const { owner, run_id: runId, fingerprint, descriptor } = context ?? {};
  if (!db || typeof db.prepare !== 'function' || typeof owner !== 'string' || owner.length < 1 || owner.length > 256 ||
      !HEX32.test(runId || '') || !HEX64.test(fingerprint || '') || !descriptor || !HEX64.test(descriptor.sha256 || '') ||
      !Number.isSafeInteger(descriptor.size_bytes) || descriptor.size_bytes < 1 || descriptor.size_bytes > 1024 ** 3 ||
      !Number.isSafeInteger(now) || now < 0 || now > Number.MAX_SAFE_INTEGER - DAY_SECONDS ||
      !Number.isSafeInteger(maxBytes) || maxBytes < 1 || maxBytes > MAX_WORKSPACE_BYTES) {
    throw new Error('CACHE_RESERVATION_INVALID');
  }
  const size = descriptor.size_bytes;
  const binding = await sha256Hex(JSON.stringify([owner, runId, fingerprint, descriptor.sha256, size, KAGGLE_CACHE_LAYOUT]));
  if (expectedBinding !== null && binding !== expectedBinding) throw new Error('CACHE_VERIFICATION_STALE');
  const generation = crypto.randomUUID().replaceAll('-', '');
  const eligible = partial ? `provider_result_json IS NULL AND json_valid(provider_observation_json)
    AND json_extract(provider_observation_json, '$.state')='cleanup_pending'
    AND json_extract(provider_observation_json, '$.checkpoint_state')='unverified'
    AND json_extract(provider_observation_json, '$.partial_result_reason')='CHECKPOINT_EXCEEDS_READ_LIMIT'
    AND json_extract(provider_observation_json, '$.checkpoint_reported_sha256')=?
    AND json_extract(provider_observation_json, '$.checkpoint_reported_size_bytes')=?` : 'cleanup_confirmed_at > 0';
  const evidence = partial ? [descriptor.sha256, size] : [];
  // One SQL statement serializes quota accounting and insertion. Expired and
  // deleting rows count until the corresponding R2 objects are confirmed gone.
  await db.prepare(`INSERT INTO cache_reservations
    (binding, owner_id, run_id, fingerprint, artifact_sha256, reserved_bytes, created_at, expires_at, state, generation)
    SELECT ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?
    WHERE EXISTS (SELECT 1 FROM training_plans WHERE id=? AND owner_id=? AND fingerprint=? AND ${eligible})
      AND (SELECT COALESCE(SUM(reserved_bytes), 0) FROM cache_reservations) + ? <= ?
    ON CONFLICT(binding) DO NOTHING`)
    .bind(binding, owner, runId, fingerprint, descriptor.sha256, size, now, now + DAY_SECONDS, generation,
      runId, owner, fingerprint, ...evidence, size, maxBytes).run();
  const row = await db.prepare(`SELECT binding, owner_id, run_id, fingerprint, artifact_sha256, reserved_bytes,
      created_at, expires_at, state, generation FROM cache_reservations WHERE binding=? AND owner_id=? AND run_id=? AND fingerprint=?
      AND EXISTS (SELECT 1 FROM training_plans WHERE id=? AND owner_id=? AND fingerprint=? AND ${eligible})`)
    .bind(binding, owner, runId, fingerprint, runId, owner, fingerprint, ...evidence).first();
  if (!row || row.artifact_sha256 !== descriptor.sha256 || row.reserved_bytes !== size || row.state !== 'active' ||
      !HEX32.test(row.generation || '')) {
    throw new Error('CACHE_CAPACITY_UNAVAILABLE');
  }
  if (row.expires_at <= now) throw new Error('CACHE_RESERVATION_EXPIRED');
  return row;
}
