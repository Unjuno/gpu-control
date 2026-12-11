import { cacheVerifiedKagglePage } from './kaggle_cache_lifecycle.js';
import { KAGGLE_ARTIFACT_PAGE_BYTES, KAGGLE_CACHE_LAYOUT } from './kaggle_artifact_cache.js';
import { loadOwnerKagglePartialCheckpointContext } from '../worker/owner_kaggle_receipt.js';
import { sha256Hex } from '../worker/sha256.js';
const PROVIDER_PAGE_BYTES = 960 * 1024;

/** Internal only: delegate must sign the saved receipt through the trusted adapter.
 * This bounded fetch budget limits calls, not dollars or provider charges. */
export async function cachePartialKaggleCheckpointPage(env, owner, runId, page, delegate) {
  if (typeof delegate !== 'function' || typeof env?.KAGGLE_CACHE_FETCH_DAILY_PAGES !== 'string' ||
      !/^[1-9][0-9]{0,3}$/.test(env.KAGGLE_CACHE_FETCH_DAILY_PAGES)) throw new Error('CACHE_FETCH_BUDGET_UNAVAILABLE');
  const limit = Number(env.KAGGLE_CACHE_FETCH_DAILY_PAGES);
  if (limit > 1200) throw new Error('CACHE_FETCH_BUDGET_UNAVAILABLE');
  const now = Math.floor(Date.now() / 1000);
  const context = await loadOwnerKagglePartialCheckpointContext(env.DB, owner, runId, now);
  if (!Number.isSafeInteger(page) || page < 0 || !Number.isSafeInteger(page * KAGGLE_ARTIFACT_PAGE_BYTES) ||
      page * KAGGLE_ARTIFACT_PAGE_BYTES >= context.descriptor.size_bytes) throw new Error('CACHE_INVALID');
  const binding = await sha256Hex(JSON.stringify([owner, runId, context.fingerprint,
    context.descriptor.sha256, context.descriptor.size_bytes, KAGGLE_CACHE_LAYOUT]));
  const beforeFetch = async () => {
    const fetchTime = Math.floor(Date.now() / 1000);
    const budget = await env.DB.prepare(`INSERT INTO cache_verification_budget (scope,window_started_at,used_pages)
      VALUES ('provider_fetch', ?, 1)
      ON CONFLICT(scope) DO UPDATE SET
        window_started_at=CASE WHEN cache_verification_budget.window_started_at <= excluded.window_started_at - 86400
          THEN excluded.window_started_at ELSE cache_verification_budget.window_started_at END,
        used_pages=CASE WHEN cache_verification_budget.window_started_at <= excluded.window_started_at - 86400
          THEN 1 ELSE cache_verification_budget.used_pages + 1 END
      WHERE cache_verification_budget.window_started_at <= excluded.window_started_at - 86400
        OR cache_verification_budget.used_pages < ?`).bind(fetchTime, limit).run();
    if (budget?.meta?.changes !== 1) throw new Error('CACHE_FETCH_BUDGET_EXCEEDED');
  };
  try {
    const bytes = await cacheVerifiedKagglePage(env, owner, runId, 'checkpoint', page, async ({context, offset, max_bytes: maxBytes}) => {
    const { integrity: _unverified, ...receipt } = context;
    const assembled = new Uint8Array(maxBytes);
      for (let cursor=0; cursor<maxBytes; cursor+=PROVIDER_PAGE_BYTES) {
        const requestOffset=offset+cursor, requestBytes=Math.min(PROVIDER_PAGE_BYTES,maxBytes-cursor);
        await beforeFetch();
        let response;
        try { response = await delegate(receipt, {offset:requestOffset, max_bytes:requestBytes, kaggle_page:true}); }
        catch { throw new Error('PROVIDER_READBACK_UNAVAILABLE'); }
        const chunk = response?.chunk, descriptor = context.descriptor, end = requestOffset + requestBytes;
        if (!response || response.state !== 'succeeded' || response.kernel_id !== `${context.account}/gc-run-${runId}` ||
        response.version !== context.version || response.runner_sha256 !== context.runner_sha256 ||
        response.private !== true || response.binding_verified !== true || !chunk || typeof chunk !== 'object' ||
        Array.isArray(chunk) || Object.keys(chunk).sort().join(',') !== 'data,eof,integrity,next_offset,offset,sha256,size_bytes' ||
        chunk.offset !== requestOffset || chunk.next_offset !== end || chunk.eof !== (end === descriptor.size_bytes) ||
        chunk.size_bytes !== descriptor.size_bytes || chunk.sha256 !== descriptor.sha256 ||
        chunk.integrity !== 'unverified_until_full_file_sha256_matches' || typeof chunk.data !== 'string' ||
        chunk.data.length !== 4 * Math.ceil(requestBytes / 3) || !/^[A-Za-z0-9+/]*={0,2}$/.test(chunk.data))
          throw new Error('PROVIDER_RESULT_INVALID');
        try {
          const decoded = atob(chunk.data);
          if (decoded.length !== requestBytes || btoa(decoded) !== chunk.data) throw new Error();
          assembled.set(Uint8Array.from(decoded, (char) => char.charCodeAt(0)),cursor);
        } catch { throw new Error('PROVIDER_RESULT_INVALID'); }
      }
      return assembled;
    }, {partial:true, expectedBinding:binding});
    return { bytes, binding };
  } catch (error) {
    if (error && typeof error === 'object' && !error.binding) error.binding = binding;
    throw error;
  }
}
