import { sha256Hex } from '../worker/sha256.js';

// Internal transfer page; the public MCP range remains at most 24 KiB.
// Store two independently authenticated provider pages in one cache page so a
// 1 GiB artifact needs fewer than 1,000 R2 reads for its full SHA-256 pass.
import { KAGGLE_ARTIFACT_PAGE_BYTES, KAGGLE_CACHE_LAYOUT } from '../worker/kaggle_cache_protocol.js';
export { KAGGLE_ARTIFACT_PAGE_BYTES, KAGGLE_CACHE_LAYOUT } from '../worker/kaggle_cache_protocol.js';
const HEX32 = /^[a-f0-9]{32}$/, HEX64 = /^[a-f0-9]{64}$/;

async function artifactBinding({ owner, runId, fingerprint, descriptor }) {
  if (typeof owner !== 'string' || owner.length < 1 || owner.length > 256 || !HEX32.test(runId || '') ||
      !HEX64.test(fingerprint || '') || !descriptor || !HEX64.test(descriptor.sha256 || '') ||
      !Number.isSafeInteger(descriptor.size_bytes) || descriptor.size_bytes < 1 || descriptor.size_bytes > 1024 ** 3) {
    throw new Error('ARTIFACT_CACHE_INVALID');
  }
  return sha256Hex(JSON.stringify([owner, runId, fingerprint, descriptor.sha256, descriptor.size_bytes, KAGGLE_CACHE_LAYOUT]));
}

/** Caller must stop concurrent cache writers before invalidating this exact artifact. */
export async function invalidateCachedKaggleArtifact({ bucket, owner, runId, fingerprint, descriptor }) {
  if (!bucket || typeof bucket.delete !== 'function') throw new Error('ARTIFACT_CACHE_INVALID');
  const binding = await artifactBinding({ owner, runId, fingerprint, descriptor });
  const count = Math.ceil(descriptor.size_bytes / KAGGLE_ARTIFACT_PAGE_BYTES);
  for (let first = 0; first < count; first += 1000) {
    const keys = Array.from({ length: Math.min(1000, count - first) }, (_, i) =>
      `kaggle-cache/${runId}/${binding}/${first + i}`);
    await bucket.delete(keys);
  }
}

/** Cache owner-bound pages; the caller must still verify the full artifact SHA-256. */
export async function readCachedKaggleArtifact({ bucket, owner, runId, fingerprint, descriptor,
  offset, length, fetchPage }) {
  if (!bucket || typeof bucket.get !== 'function' || typeof bucket.put !== 'function' ||
      !descriptor ||
      !Number.isSafeInteger(offset) || offset < 0 || offset >= descriptor.size_bytes ||
      !Number.isSafeInteger(length) || length < 1 || length > 24576 || typeof fetchPage !== 'function') {
    throw new Error('ARTIFACT_CACHE_INVALID');
  }
  const binding = await artifactBinding({ owner, runId, fingerprint, descriptor });
  const end = Math.min(offset + length, descriptor.size_bytes);
  const result = new Uint8Array(end - offset);
  for (let cursor = offset; cursor < end;) {
    const page = Math.floor(cursor / KAGGLE_ARTIFACT_PAGE_BYTES);
    const start = page * KAGGLE_ARTIFACT_PAGE_BYTES;
    const pageSize = Math.min(KAGGLE_ARTIFACT_PAGE_BYTES, descriptor.size_bytes - start);
    const key = `kaggle-cache/${runId}/${binding}/${page}`;
    let object = await bucket.get(key), bytes;
    if (object) {
      const meta = object.customMetadata;
      if (object.size !== pageSize || meta?.binding !== binding || meta?.page !== String(page) ||
          !HEX64.test(meta?.sha256 || '') || typeof object.arrayBuffer !== 'function') throw new Error('ARTIFACT_CACHE_INVALID');
      bytes = new Uint8Array(await object.arrayBuffer());
      if (bytes.length !== pageSize || await sha256Hex(bytes) !== meta.sha256) throw new Error('ARTIFACT_CACHE_INVALID');
    } else {
      bytes = await fetchPage(start, pageSize);
      if (!(bytes instanceof Uint8Array) || bytes.length !== pageSize) throw new Error('ARTIFACT_CACHE_INVALID');
      await bucket.put(key, bytes, { customMetadata: { binding, page: String(page), sha256: await sha256Hex(bytes) } });
    }
    const take = Math.min(end - cursor, pageSize - (cursor - start));
    result.set(bytes.subarray(cursor - start, cursor - start + take), cursor - offset);
    cursor += take;
  }
  return result;
}
