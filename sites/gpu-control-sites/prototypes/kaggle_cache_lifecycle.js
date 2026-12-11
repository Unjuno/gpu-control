import { sha256Hex } from '../worker/sha256.js';
import { loadOwnerKaggleChunkContext } from '../worker/owner_kaggle_receipt.js';
import { reserveVerifiedKaggleCache } from './kaggle_cache_reservation.js';
import { KAGGLE_ARTIFACT_PAGE_BYTES } from './kaggle_artifact_cache.js';

function pageKey(runId, binding, generation, page) { return `kaggle-cache/${runId}/${binding}/${generation}/${page}`; }

async function contextBinding(env, owner, runId, selection) {
  const context = await loadOwnerKaggleChunkContext(env.DB, owner, runId, selection, Math.floor(Date.now() / 1000));
  const { descriptor, fingerprint } = context;
  const binding = await sha256Hex(JSON.stringify([owner, runId, fingerprint, descriptor.sha256, descriptor.size_bytes]));
  return { context, binding };
}

/** The provider callback must return bytes from the authenticated, receipt-bound page transport. */
export async function cacheVerifiedKagglePage(env, owner, runId, selection, page, fetchPage) {
  if (!env?.BUCKET || typeof env.BUCKET.put !== 'function' || typeof env.BUCKET.get !== 'function' ||
      !Number.isSafeInteger(page) || page < 0 || typeof fetchPage !== 'function') throw new Error('CACHE_INVALID');
  const reservation = await reserveVerifiedKaggleCache(env, owner, runId, selection);
  const { context, binding } = await contextBinding(env, owner, runId, selection);
  const generation = reservation.generation;
  const size = context.descriptor.size_bytes;
  const offset = page * KAGGLE_ARTIFACT_PAGE_BYTES;
  if (reservation.binding !== binding || !Number.isSafeInteger(offset) || offset >= size) throw new Error('CACHE_INVALID');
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
    const object = await env.BUCKET.get(key);
    if (!object || object.size !== pageSize || object.customMetadata?.binding !== binding ||
        object.customMetadata?.generation !== generation || object.customMetadata?.page !== String(page) ||
        !/^[a-f0-9]{64}$/.test(object.customMetadata?.sha256 || ''))
      throw new Error('CACHE_PAGE_INVALID');
    const bytes = new Uint8Array(await object.arrayBuffer());
    if (bytes.length !== pageSize || await sha256Hex(bytes) !== object.customMetadata.sha256) throw new Error('CACHE_PAGE_INVALID');
    return bytes;
  }
  // An exception or lost response deliberately leaves this claim pending.
  // Cleanup cannot release its capacity until the writer is reconciled.
  const bytes = await fetchPage({ context, offset, max_bytes: pageSize });
  if (!(bytes instanceof Uint8Array) || bytes.length !== pageSize) throw new Error('CACHE_PAGE_INVALID');
  const digest = await sha256Hex(bytes);
  await env.BUCKET.put(key, bytes, { customMetadata: { binding, generation, page: String(page), sha256: digest } });
  const object = await env.BUCKET.get(key);
  if (!object || object.size !== pageSize || object.customMetadata?.binding !== binding ||
      object.customMetadata?.generation !== generation || object.customMetadata?.page !== String(page) || object.customMetadata?.sha256 !== digest ||
      await sha256Hex(new Uint8Array(await object.arrayBuffer())) !== digest) throw new Error('CACHE_PAGE_INVALID');
  const finished = await env.DB.prepare(`UPDATE cache_page_writers SET state='written'
    WHERE binding=? AND generation=? AND page=? AND writer_id=? AND state='writing'`).bind(binding, generation, page, writerId).run();
  if (finished?.meta?.changes !== 1) throw new Error('CACHE_WRITE_UNCERTAIN');
  return bytes;
}

/** Delete only owned pages; retain reservation if any writer or deletion is uncertain. */
export async function cleanupVerifiedKaggleCache(env, owner, runId, selection) {
  if (!env?.BUCKET || typeof env.BUCKET.get !== 'function' || typeof env.BUCKET.delete !== 'function' ||
      typeof env.DB?.batch !== 'function') throw new Error('CACHE_INVALID');
  const { binding } = await contextBinding(env, owner, runId, selection);
  const initial = await env.DB.prepare('SELECT state,generation FROM cache_reservations WHERE binding=? AND owner_id=? AND run_id=?')
    .bind(binding, owner, runId).first();
  if (!initial) return { state: 'unknown' };
  if (!/^[a-f0-9]{32}$/.test(initial.generation || '')) throw new Error('CACHE_INVALID');
  const generation = initial.generation;
  await env.DB.prepare(`UPDATE cache_reservations SET state='deleting'
    WHERE binding=? AND generation=? AND owner_id=? AND run_id=? AND state='active'`).bind(binding, generation, owner, runId).run();
  const row = await env.DB.prepare('SELECT state,generation FROM cache_reservations WHERE binding=? AND generation=? AND owner_id=? AND run_id=?')
    .bind(binding, generation, owner, runId).first();
  if (!row) return { state: 'unknown' };
  if (row.state !== 'deleting') throw new Error('CACHE_INVALID');
  const pending = await env.DB.prepare(`SELECT COUNT(*) AS n FROM cache_page_writers WHERE binding=? AND generation=? AND state='writing'`)
    .bind(binding, generation).first();
  if (!pending || !Number.isSafeInteger(pending.n)) throw new Error('CACHE_INVALID');
  if (pending.n > 0) return { state: 'writers_pending' };
  const pages = await env.DB.prepare(`SELECT page FROM cache_page_writers WHERE binding=? AND generation=? AND state='written'`)
    .bind(binding, generation).all();
  if (!Array.isArray(pages?.results) || pages.results.length > 1200 ||
      pages.results.some(({ page }) => !Number.isSafeInteger(page) || page < 0 || page >= 1200)) throw new Error('CACHE_INVALID');
  const keys = pages.results.map(({ page }) => pageKey(runId, binding, generation, page));
  for (let i = 0; i < keys.length; i += 1000) await env.BUCKET.delete(keys.slice(i, i + 1000));
  for (const key of keys) if (await env.BUCKET.get(key)) throw new Error('CACHE_DELETE_UNCONFIRMED');
  await env.DB.batch([
    env.DB.prepare(`DELETE FROM cache_page_writers WHERE binding=? AND generation=? AND state='written'`).bind(binding, generation),
    env.DB.prepare(`DELETE FROM cache_reservations WHERE binding=? AND generation=? AND owner_id=? AND run_id=? AND state='deleting'
      AND NOT EXISTS (SELECT 1 FROM cache_page_writers WHERE binding=? AND generation=?)`).bind(binding, generation, owner, runId, binding, generation),
  ]);
  const remaining = await env.DB.prepare('SELECT state FROM cache_reservations WHERE binding=? AND generation=? AND owner_id=? AND run_id=?')
    .bind(binding, generation, owner, runId).first();
  return { state: remaining ? 'writers_pending' : 'cleaned' };
}
