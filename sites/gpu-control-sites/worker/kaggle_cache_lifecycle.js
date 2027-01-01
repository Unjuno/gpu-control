import { sha256Hex } from './sha256.js';
import { loadOwnerKaggleChunkContext, loadOwnerKagglePartialCheckpointContext } from './owner_kaggle_receipt.js';
import { reserveVerifiedKaggleCache } from './kaggle_cache_reservation.js';
import { KAGGLE_ARTIFACT_PAGE_BYTES, KAGGLE_CACHE_LAYOUT } from './kaggle_cache_protocol.js';
import { getKaggleCacheObject, putKaggleCacheObject, deleteKaggleCacheObjects } from './run_artifacts.js';

function pageKey(runId, binding, generation, page) { return `kaggle-cache/${runId}/${binding}/${generation}/${page}`; }
// Leave room for D1 and other R2 calls within a single Worker invocation.
const CLEANUP_PAGE_BATCH = 64;

/** Verify bytes in page order against the saved full-artifact SHA-256. */
export async function verifyCachedKaggleArtifact(env, owner, runId, selection, { partial = false } = {}) {
  if (!env?.BUCKET || typeof env.BUCKET.get !== 'function' || typeof crypto.DigestStream !== 'function' ||
      typeof env.KAGGLE_CACHE_VERIFY_MAX_PAGES !== 'string' || !/^[1-9][0-9]{0,3}$/.test(env.KAGGLE_CACHE_VERIFY_MAX_PAGES) ||
      typeof env.KAGGLE_CACHE_VERIFY_DAILY_PAGES !== 'string' || !/^[1-9][0-9]{0,5}$/.test(env.KAGGLE_CACHE_VERIFY_DAILY_PAGES))
    throw new Error('CACHE_VERIFICATION_UNAVAILABLE');
  const limit = Number(env.KAGGLE_CACHE_VERIFY_MAX_PAGES), dailyLimit = Number(env.KAGGLE_CACHE_VERIFY_DAILY_PAGES);
  if (limit > 1200 || dailyLimit > 100000) throw new Error('CACHE_VERIFICATION_UNAVAILABLE');
  const { context, binding } = await contextBinding(env, owner, runId, selection, partial);
  const reservation = await env.DB.prepare(`SELECT generation,state FROM cache_reservations
    WHERE binding=? AND owner_id=? AND run_id=? AND expires_at>?`)
    .bind(binding, owner, runId, Math.floor(Date.now() / 1000)).first();
  if (!reservation || reservation.state !== 'active') throw new Error('CACHE_PAGE_NOT_READY');
  if (!/^[a-f0-9]{32}$/.test(reservation.generation || '')) throw new Error('CACHE_INVALID');
  const generation = reservation.generation, descriptor = context.descriptor;
  const pageCount = Math.ceil(descriptor.size_bytes / KAGGLE_ARTIFACT_PAGE_BYTES);
  if (pageCount > limit) throw new Error('CACHE_VERIFICATION_LIMIT');
  const claims = await env.DB.prepare(`SELECT page,state FROM cache_page_writers WHERE binding=? AND generation=? ORDER BY page`)
    .bind(binding, generation).all();
  if (!Array.isArray(claims?.results) || claims.results.length !== pageCount ||
      claims.results.some((claim, index) => claim.page !== index || claim.state !== 'written')) throw new Error('CACHE_PAGE_NOT_READY');
  const now = Math.floor(Date.now() / 1000);
  // Account the maximum page reads before the first R2 read. Failures retain
  // the reservation so repeated errors cannot bypass the workspace limit.
  const budget = await env.DB.prepare(`INSERT INTO cache_verification_budget (scope,window_started_at,used_pages)
    SELECT 'workspace', ?, ? WHERE ? <= ?
    ON CONFLICT(scope) DO UPDATE SET
      window_started_at=CASE WHEN cache_verification_budget.window_started_at <= excluded.window_started_at - 86400
        THEN excluded.window_started_at ELSE cache_verification_budget.window_started_at END,
      used_pages=CASE WHEN cache_verification_budget.window_started_at <= excluded.window_started_at - 86400
        THEN excluded.used_pages ELSE cache_verification_budget.used_pages + excluded.used_pages END
    WHERE cache_verification_budget.window_started_at <= excluded.window_started_at - 86400
      OR cache_verification_budget.used_pages + excluded.used_pages <= ?`)
    .bind(now, pageCount, pageCount, dailyLimit, dailyLimit).run();
  if (budget?.meta?.changes !== 1) throw new Error('CACHE_VERIFICATION_BUDGET_EXCEEDED');
  const stream = new crypto.DigestStream('SHA-256'), writer = stream.getWriter();
  // Aborting a DigestStream may reject its digest promise before it is awaited.
  const digestPromise = stream.digest;
  digestPromise.catch(() => {});
  try {
    for (let page = 0; page < pageCount; page++) {
      const object = await getKaggleCacheObject(env,pageKey(runId, binding, generation, page));
      const expectedSize = Math.min(KAGGLE_ARTIFACT_PAGE_BYTES, descriptor.size_bytes - page * KAGGLE_ARTIFACT_PAGE_BYTES);
      if (!object || object.size !== expectedSize || object.customMetadata?.binding !== binding ||
          object.customMetadata?.generation !== generation || object.customMetadata?.page !== String(page) ||
          !/^[a-f0-9]{64}$/.test(object.customMetadata?.sha256 || '')) throw new Error('CACHE_PAGE_INVALID');
      const bytes = new Uint8Array(await object.arrayBuffer());
      if (bytes.length !== expectedSize || await sha256Hex(bytes) !== object.customMetadata.sha256) throw new Error('CACHE_PAGE_INVALID');
      await writer.write(bytes);
    }
    await writer.close();
    const actual = [...new Uint8Array(await digestPromise)].map((value) => value.toString(16).padStart(2, '0')).join('');
    const current = await env.DB.prepare(`SELECT state FROM cache_reservations
      WHERE binding=? AND generation=? AND owner_id=? AND run_id=? AND expires_at>?`)
      .bind(binding, generation, owner, runId, Math.floor(Date.now() / 1000)).first();
    if (current?.state !== 'active') throw new Error('CACHE_VERIFICATION_STALE');
    if (partial) {
      try {
        if ((await contextBinding(env, owner, runId, selection, partial)).binding !== binding) throw new Error();
      } catch { throw await staleCacheError(env, owner, runId, binding, generation); }
    }
    if (actual !== descriptor.sha256) {
      let cleanup = 'unknown';
      try { cleanup = (await cleanupCacheGeneration(env, owner, runId, binding, generation)).state; } catch { /* keep reservation */ }
      return { state: 'checksum_mismatch', cleanup };
    }
    return { state: partial ? 'matches_provider_report' : 'verified', sha256: actual, size_bytes: descriptor.size_bytes };
  } catch (error) {
    try { await writer.abort(); } catch { /* already closed */ }
    if (error?.message === 'CACHE_PAGE_INVALID') {
      let cleanup = 'unknown';
      try { cleanup = (await cleanupCacheGeneration(env, owner, runId, binding, generation)).state; } catch { /* keep reservation */ }
      return { state: 'page_corrupt', cleanup };
    }
    throw error;
  }
}

async function contextBinding(env, owner, runId, selection, partial = false) {
  if (typeof partial !== 'boolean' || partial && selection !== 'checkpoint') throw new Error('CACHE_INVALID');
  const context = partial ? await loadOwnerKagglePartialCheckpointContext(env.DB, owner, runId, Math.floor(Date.now() / 1000))
    : await loadOwnerKaggleChunkContext(env.DB, owner, runId, selection, Math.floor(Date.now() / 1000));
  const { descriptor, fingerprint } = context;
  const binding = await sha256Hex(JSON.stringify([owner, runId, fingerprint, descriptor.sha256, descriptor.size_bytes, KAGGLE_CACHE_LAYOUT]));
  return { context, binding };
}

/** The provider callback must return bytes from the authenticated, receipt-bound page transport. */
export async function cacheVerifiedKagglePage(env, owner, runId, selection, page, fetchPage, { partial = false, expectedBinding = null, beforeFetch = null } = {}) {
  if (!env?.BUCKET || typeof env.BUCKET.put !== 'function' || typeof env.BUCKET.get !== 'function' ||
      !Number.isSafeInteger(page) || page < 0 || typeof fetchPage !== 'function' || beforeFetch !== null && typeof beforeFetch !== 'function' ||
      expectedBinding !== null && (typeof expectedBinding !== 'string' || !/^[a-f0-9]{64}$/.test(expectedBinding)))
    throw new Error('CACHE_INVALID');
  const reservation = await reserveVerifiedKaggleCache(env, owner, runId, selection, { partial, expectedBinding });
  let context, binding;
  try { ({ context, binding } = await contextBinding(env, owner, runId, selection, partial)); }
  catch { throw await staleCacheError(env, owner, runId, reservation.binding, reservation.generation); }
  const generation = reservation.generation;
  const size = context.descriptor.size_bytes;
  const offset = page * KAGGLE_ARTIFACT_PAGE_BYTES;
  if (reservation.binding !== binding) throw await staleCacheError(env, owner, runId, reservation.binding, generation);
  if (!Number.isSafeInteger(offset) || offset >= size) throw new Error('CACHE_INVALID');
  const pageSize = Math.min(KAGGLE_ARTIFACT_PAGE_BYTES, size - offset);
  const writerId = crypto.randomUUID().replaceAll('-', '');
  const now = Math.floor(Date.now() / 1000);
  const claim = await env.DB.prepare(`INSERT INTO cache_page_writers (binding,generation,page,writer_id,state)
    SELECT ?, ?, ?, ?, 'writing' WHERE EXISTS (SELECT 1 FROM cache_reservations
      WHERE binding=? AND generation=? AND owner_id=? AND run_id=? AND state='active' AND expires_at>?)
    ON CONFLICT(binding,generation,page) DO NOTHING`).bind(binding, generation, page, writerId, binding, generation, owner, runId, now).run();
  const key = pageKey(runId, binding, generation, page);
  if (claim?.meta?.changes !== 1) {
    const existing = await env.DB.prepare('SELECT state FROM cache_page_writers WHERE binding=? AND generation=? AND page=?').bind(binding, generation, page).first();
    if (existing?.state !== 'written') throw new Error('CACHE_PAGE_BUSY');
    const object = await getKaggleCacheObject(env,key);
    if (!object || object.size !== pageSize || object.customMetadata?.binding !== binding ||
        object.customMetadata?.generation !== generation || object.customMetadata?.page !== String(page) ||
        !/^[a-f0-9]{64}$/.test(object.customMetadata?.sha256 || ''))
      throw new Error('CACHE_PAGE_INVALID');
    const bytes = new Uint8Array(await object.arrayBuffer());
    if (bytes.length !== pageSize || await sha256Hex(bytes) !== object.customMetadata.sha256) throw new Error('CACHE_PAGE_INVALID');
    return bytes;
  }
  // No object write has begun before fetch and validation complete. Release
  // this writer on a failed read; ambiguous writes below retain their claim.
  let bytes;
  try {
    if (beforeFetch) await beforeFetch();
    bytes = await fetchPage({ context, offset, max_bytes: pageSize });
    if (!(bytes instanceof Uint8Array) || bytes.length !== pageSize) throw new Error('CACHE_PAGE_INVALID');
  } catch (error) {
    await env.DB.prepare(`DELETE FROM cache_page_writers WHERE binding=? AND generation=? AND page=? AND writer_id=? AND state='writing'`)
      .bind(binding, generation, page, writerId).run();
    throw error;
  }
  const digest = await sha256Hex(bytes);
  await putKaggleCacheObject(env,key,bytes,{ binding, generation, page: String(page), sha256: digest });
  const object = await getKaggleCacheObject(env,key);
  if (!object || object.size !== pageSize || object.customMetadata?.binding !== binding ||
      object.customMetadata?.generation !== generation || object.customMetadata?.page !== String(page) || object.customMetadata?.sha256 !== digest ||
      await sha256Hex(new Uint8Array(await object.arrayBuffer())) !== digest) throw new Error('CACHE_PAGE_INVALID');
  const finished = await env.DB.prepare(`UPDATE cache_page_writers SET state='written'
    WHERE binding=? AND generation=? AND page=? AND writer_id=? AND state='writing'`).bind(binding, generation, page, writerId).run();
  if (finished?.meta?.changes !== 1) throw new Error('CACHE_WRITE_UNCERTAIN');
  return bytes;
}

/** Delete only owned pages; retain reservation if any writer or deletion is uncertain. */
export async function cleanupVerifiedKaggleCache(env, owner, runId, selection, { partial = false } = {}) {
  if (!env?.BUCKET || typeof env.BUCKET.get !== 'function' || typeof env.BUCKET.delete !== 'function' ||
      typeof env.DB?.batch !== 'function') throw new Error('CACHE_INVALID');
  const { binding } = await contextBinding(env, owner, runId, selection, partial);
  return cleanupOwnedKaggleCacheBinding(env, owner, runId, binding);
}

/** Recover cleanup even if a run's partial observation has since changed. */
export async function cleanupOwnedKaggleCacheBinding(env, owner, runId, binding) {
  if (typeof owner !== 'string' || !owner || !/^[a-f0-9]{32}$/.test(runId || '') ||
      !/^[a-f0-9]{64}$/.test(binding || '') || !env?.DB || !env?.BUCKET)
    throw new Error('CACHE_INVALID');
  const initial = await env.DB.prepare('SELECT state,generation FROM cache_reservations WHERE binding=? AND owner_id=? AND run_id=?')
    .bind(binding, owner, runId).first();
  if (!initial) return { state: 'unknown' };
  if (!/^[a-f0-9]{32}$/.test(initial.generation || '')) throw new Error('CACHE_INVALID');
  return cleanupCacheGeneration(env, owner, runId, binding, initial.generation);
}

// The generation selected by the sweeper must remain fixed: a new reservation
// can reuse the binding after an old one has been removed.
export async function sweepExpiredKaggleCache(env, now = Math.floor(Date.now() / 1000), { owner = null } = {}) {
  if (!Number.isSafeInteger(now) || now < 0 || !env?.DB || !env?.BUCKET ||
      owner !== null && (typeof owner !== 'string' || !owner || owner.length > 256)) throw new Error('CACHE_INVALID');
  const candidate = await env.DB.prepare(`SELECT binding,generation,owner_id,run_id FROM cache_reservations r
    WHERE expires_at<=? AND (? IS NULL OR owner_id=?) AND state IN ('active','deleting') AND NOT EXISTS
      (SELECT 1 FROM cache_page_writers w WHERE w.binding=r.binding AND w.generation=r.generation AND w.state='writing')
    ORDER BY expires_at,binding LIMIT 1`).bind(now,owner,owner).first();
  if (!candidate) {
    // An interrupted writer is not proof that its R2 write stopped. Surface
    // it rather than reporting an empty queue or releasing its reservation.
    const pending=await env.DB.prepare(`SELECT 1 AS pending FROM cache_reservations r
      WHERE expires_at<=? AND (? IS NULL OR owner_id=?) AND state IN ('active','deleting') AND EXISTS
        (SELECT 1 FROM cache_page_writers w WHERE w.binding=r.binding AND w.generation=r.generation AND w.state='writing')
      LIMIT 1`).bind(now,owner,owner).first();
    return { state: pending ? 'writers_pending' : 'idle' };
  }
  if (typeof candidate.owner_id !== 'string' || !candidate.owner_id ||
      !/^[a-f0-9]{32}$/.test(candidate.run_id || '') || !/^[a-f0-9]{64}$/.test(candidate.binding || '') ||
      !/^[a-f0-9]{32}$/.test(candidate.generation || '')) throw new Error('CACHE_INVALID');
  return cleanupCacheGeneration(env, candidate.owner_id, candidate.run_id, candidate.binding, candidate.generation, now);
}

async function cleanupCacheGeneration(env, owner, runId, binding, generation, expiresBefore = null) {
  if (!env?.BUCKET || typeof env.BUCKET.get !== 'function' || typeof env.BUCKET.delete !== 'function' ||
      typeof env.DB?.batch !== 'function') throw new Error('CACHE_INVALID');
  await env.DB.prepare(`UPDATE cache_reservations SET state='deleting'
    WHERE binding=? AND generation=? AND owner_id=? AND run_id=? AND state='active'
    AND (? IS NULL OR expires_at<=?)`).bind(binding, generation, owner, runId, expiresBefore, expiresBefore).run();
  const row = await env.DB.prepare('SELECT state,generation,expires_at FROM cache_reservations WHERE binding=? AND generation=? AND owner_id=? AND run_id=?')
    .bind(binding, generation, owner, runId).first();
  if (!row) return { state: 'unknown' };
  if (expiresBefore !== null && row.expires_at > expiresBefore) return { state: 'not_expired' };
  if (row.state !== 'deleting') throw new Error('CACHE_INVALID');
  const pending = await env.DB.prepare(`SELECT COUNT(*) AS n FROM cache_page_writers WHERE binding=? AND generation=? AND state='writing'`)
    .bind(binding, generation).first();
  if (!pending || !Number.isSafeInteger(pending.n)) throw new Error('CACHE_INVALID');
  if (pending.n > 0) return { state: 'writers_pending' };
  const pages = await env.DB.prepare(`SELECT page FROM cache_page_writers WHERE binding=? AND generation=? AND state='written'
    ORDER BY page LIMIT ${CLEANUP_PAGE_BATCH}`)
    .bind(binding, generation).all();
  if (!Array.isArray(pages?.results) || pages.results.length > CLEANUP_PAGE_BATCH ||
      pages.results.some(({ page }) => !Number.isSafeInteger(page) || page < 0 || page >= 1200)) throw new Error('CACHE_INVALID');
  const keys = pages.results.map(({ page }) => pageKey(runId, binding, generation, page));
  if (keys.length) await deleteKaggleCacheObjects(env,keys);
  for (const key of keys) if (await getKaggleCacheObject(env,key)) throw new Error('CACHE_DELETE_UNCONFIRMED');
  const statements = [];
  if (keys.length) statements.push(env.DB.prepare(`DELETE FROM cache_page_writers
    WHERE binding=? AND generation=? AND state='written' AND page IN (${keys.map(() => '?').join(',')})`)
    .bind(binding, generation, ...pages.results.map(({ page }) => page)));
  statements.push(
    env.DB.prepare(`DELETE FROM cache_reservations WHERE binding=? AND generation=? AND owner_id=? AND run_id=? AND state='deleting'
      AND NOT EXISTS (SELECT 1 FROM cache_page_writers WHERE binding=? AND generation=?)`).bind(binding, generation, owner, runId, binding, generation),
  );
  await env.DB.batch(statements);
  const remaining = await env.DB.prepare('SELECT state FROM cache_reservations WHERE binding=? AND generation=? AND owner_id=? AND run_id=?')
    .bind(binding, generation, owner, runId).first();
  return { state: remaining ? 'cleanup_pending' : 'cleaned' };
}

async function staleCacheError(env, owner, runId, binding, generation) {
  let cleanup = 'unknown';
  try { cleanup = (await cleanupCacheGeneration(env, owner, runId, binding, generation)).state; } catch { /* retain reservation */ }
  const error = new Error('CACHE_VERIFICATION_STALE');
  error.binding = binding;
  error.cleanup = cleanup;
  return error;
}
