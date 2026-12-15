import test from 'node:test';
import assert from 'node:assert/strict';
import { KAGGLE_ARTIFACT_PAGE_BYTES, readCachedKaggleArtifact, invalidateCachedKaggleArtifact } from './kaggle_artifact_cache.js';
import { sha256Hex } from '../worker/sha256.js';

function bucket() {
  const objects = new Map();
  return { objects, async get(key) { return objects.get(key) ?? null; },
    async delete(keys) { for (const key of Array.isArray(keys) ? keys : [keys]) objects.delete(key); },
    async put(key, bytes, options) {
      const data = Uint8Array.from(bytes);
      objects.set(key, { size: data.length, customMetadata: options.customMetadata,
        async arrayBuffer() { return data.slice().buffer; } });
    } };
}

test('a maximum checkpoint fits below the one-invocation page-read budget', () => {
  assert.equal(Math.ceil(1024 ** 3 / KAGGLE_ARTIFACT_PAGE_BYTES),547);
  assert.ok(Math.ceil(1024 ** 3 / KAGGLE_ARTIFACT_PAGE_BYTES) < 950);
});

test('new page geometry uses a distinct binding and does not overwrite old cache', async () => {
  const store=bucket(), runId='1'.repeat(32), fingerprint='2'.repeat(64), data=Uint8Array.from([1,2,3]);
  const descriptor={size_bytes:data.length,sha256:'a'.repeat(64)};
  const oldBinding=await sha256Hex(JSON.stringify(['owner',runId,fingerprint,descriptor.sha256,descriptor.size_bytes]));
  const oldKey=`kaggle-cache/${runId}/${oldBinding}/0`;
  await store.put(oldKey,data,{customMetadata:{binding:oldBinding,page:'0',sha256:await sha256Hex(data)}});
  const options={bucket:store,owner:'owner',runId,fingerprint,descriptor,offset:0,length:3,fetchPage:async()=>data};
  assert.deepEqual(await readCachedKaggleArtifact(options),data);
  assert.equal(store.objects.size,2);
  await invalidateCachedKaggleArtifact(options);
  assert.equal(store.objects.size,1);
  assert.ok(store.objects.has(oldKey));
});

test('one provider page serves repeated and adjacent ranges without repeating the provider read', async () => {
  const data = Uint8Array.from({ length: 80000 }, (_, i) => i % 251), store = bucket();
  const descriptor = { size_bytes: data.length, sha256: 'a'.repeat(64) };
  let calls = 0;
  const options = { bucket: store, owner: 'owner', runId: '1'.repeat(32), fingerprint: '2'.repeat(64),
    descriptor, fetchPage: async (offset, size) => { calls++; return data.slice(offset, offset + size); } };
  assert.deepEqual(await readCachedKaggleArtifact({ ...options, offset: 0, length: 24576 }), data.slice(0, 24576));
  assert.deepEqual(await readCachedKaggleArtifact({ ...options, offset: 24576, length: 24576 }), data.slice(24576, 49152));
  assert.equal(calls, 1);
});

test('a checksum mismatch invalidates only the selected owner and artifact cache', async () => {
  const store = bucket(), data = Uint8Array.from([1, 2, 3]);
  const options = { bucket: store, owner: 'owner', runId: '1'.repeat(32), fingerprint: '2'.repeat(64),
    descriptor: { size_bytes: data.length, sha256: 'a'.repeat(64) }, offset: 0, length: 3,
    fetchPage: async () => data };
  await readCachedKaggleArtifact(options);
  await readCachedKaggleArtifact({ ...options, owner: 'another-owner' });
  await invalidateCachedKaggleArtifact(options);
  assert.equal(store.objects.size, 1);
  let refetched = 0;
  await readCachedKaggleArtifact({ ...options, fetchPage: async () => { refetched++; return data; } });
  assert.equal(refetched, 1);
});

test('cached page corruption fails closed without silently returning or refetching bytes', async () => {
  const store = bucket(), data = Uint8Array.from([1, 2, 3]);
  const options = { bucket: store, owner: 'owner', runId: '1'.repeat(32), fingerprint: '2'.repeat(64),
    descriptor: { size_bytes: 3, sha256: 'a'.repeat(64) }, offset: 0, length: 3,
    fetchPage: async () => data };
  await readCachedKaggleArtifact(options);
  const item = [...store.objects.values()][0];
  item.arrayBuffer = async () => Uint8Array.from([9, 2, 3]).buffer;
  await assert.rejects(readCachedKaggleArtifact({ ...options, fetchPage: () => assert.fail('no refetch') }), /ARTIFACT_CACHE_INVALID/);
});

test('a range crossing a page boundary reads each page once and binds cache to owner and artifact', async () => {
  const data = Uint8Array.from({ length: KAGGLE_ARTIFACT_PAGE_BYTES + 20 }, (_, i) => i % 251), store = bucket();
  let calls = 0;
  const options = { bucket: store, owner: 'owner', runId: '1'.repeat(32), fingerprint: '2'.repeat(64),
    descriptor: { size_bytes: data.length, sha256: 'a'.repeat(64) }, offset: KAGGLE_ARTIFACT_PAGE_BYTES - 5,
    length: 10, fetchPage: async (offset, size) => { calls++; return data.slice(offset, offset + size); } };
  assert.deepEqual(await readCachedKaggleArtifact(options), data.slice(options.offset, options.offset + 10));
  assert.equal(calls, 2);
  await readCachedKaggleArtifact(options);
  assert.equal(calls, 2);
  await readCachedKaggleArtifact({ ...options, owner: 'another-owner' });
  assert.equal(calls, 4);
});
