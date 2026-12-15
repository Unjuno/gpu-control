import { sha256Hex } from "./sha256.js";
import { GOOGLE_COLAB_MAX_ARTIFACT_BYTES } from "./google_colab_execution_limits.js";
import { MAX_EXPERIMENT_ARTIFACT_CHUNK_BYTES } from "./artifact_transfer_policy.js";
import { KAGGLE_ARTIFACT_PAGE_BYTES } from './kaggle_cache_protocol.js';

const RUN_ARTIFACT_ID = "result-json-v1";
const RUN_ARTIFACT_MAX_BYTES = 8 * 1024;

const OWNER_RUNPOD_INPUT_KEY=/^runpod\/inputs\/[a-f0-9]{32}\/[a-f0-9]{64}\/(source|wheelhouse)\/[a-f0-9]{64}$/;

export async function putOwnerRunpodInputStream(env,{key,body,sha256,metadata}) {
  if (typeof env?.BUCKET?.put!=='function' || !OWNER_RUNPOD_INPUT_KEY.test(key||'') ||
      !/^[a-f0-9]{64}$/.test(sha256||'') || !body || !metadata) throw new Error('RUNPOD_INPUT_STORAGE_INVALID');
  const digest=Uint8Array.from(sha256.match(/../g),byte=>parseInt(byte,16));
  return env.BUCKET.put(key,body,{sha256:digest.buffer,onlyIf:new Headers({'If-None-Match':'*'}),customMetadata:metadata});
}

export async function getOwnerRunpodInputStream(env,key) {
  if (typeof env?.BUCKET?.get!=='function' || !OWNER_RUNPOD_INPUT_KEY.test(key||''))
    throw new Error('RUNPOD_INPUT_STORAGE_INVALID');
  return env.BUCKET.get(key);
}

export async function deleteOwnerRunpodInputObject(env,key) {
  if (typeof env?.BUCKET?.delete!=='function' || !OWNER_RUNPOD_INPUT_KEY.test(key||''))
    throw new Error('RUNPOD_INPUT_STORAGE_INVALID');
  return env.BUCKET.delete(key);
}

/** R2 verifies the complete incoming stream against the signed SHA-256.
 * D1 reservation, owner binding, and declared output validation happen first. */
export async function putOwnerRunpodArtifactStream(env, {key,body,sha256,metadata}) {
  if (typeof env?.BUCKET?.put !== 'function' || !body ||
      typeof key !== 'string' || !/^runpod\/runs\/[a-f0-9]{32}\/[a-f0-9]{64}\/[a-f0-9]{64}\/[a-f0-9]{64}$/.test(key) ||
      !/^[a-f0-9]{64}$/.test(sha256 || '') || !metadata || typeof metadata !== 'object')
    throw new Error('RUNPOD_ARTIFACT_STORAGE_INVALID');
  const checksum=Uint8Array.from(sha256.match(/../g), value=>parseInt(value,16));
  return env.BUCKET.put(key,body,{sha256:checksum.buffer,onlyIf:new Headers({'If-None-Match':'*'}),customMetadata:metadata});
}

/** A bounded R2 range from a previously verified, immutable owner-run object. */
export async function getOwnerRunpodArtifactChunk(env,{key,expected,offset,maxBytes}) {
  if (typeof env?.BUCKET?.get !== 'function' || typeof key !== 'string' ||
      !/^runpod\/runs\/[a-f0-9]{32}\/[a-f0-9]{64}\/[a-f0-9]{64}\/[a-f0-9]{64}$/.test(key) ||
      !expected || !/^[a-f0-9]{32}$/.test(expected.run_id || '') ||
      !/^[a-f0-9]{64}$/.test(expected.owner_binding_sha256 || '') ||
      !/^[a-f0-9]{64}$/.test(expected.artifact_id || '') || !/^[a-f0-9]{64}$/.test(expected.sha256 || '') ||
      !Number.isSafeInteger(expected.size_bytes) || expected.size_bytes<1 || expected.size_bytes>1024**3 ||
      !Number.isSafeInteger(offset) || offset<0 || offset>=expected.size_bytes ||
      !Number.isSafeInteger(maxBytes) || maxBytes<1 || maxBytes>MAX_EXPERIMENT_ARTIFACT_CHUNK_BYTES)
    throw new Error('RUNPOD_ARTIFACT_READ_INVALID');
  const length=Math.min(maxBytes,expected.size_bytes-offset);
  const object=await env.BUCKET.get(key,{range:{offset,length}});
  if (!object || object.size!==expected.size_bytes || object.range?.offset!==offset || object.range?.length!==length ||
      object.customMetadata?.run_id!==expected.run_id || object.customMetadata?.owner_binding_sha256!==expected.owner_binding_sha256 ||
      object.customMetadata?.artifact_id!==expected.artifact_id || object.customMetadata?.sha256!==expected.sha256)
    throw new Error('RUNPOD_ARTIFACT_METADATA_MISMATCH');
  const bytes=new Uint8Array(await object.arrayBuffer());
  if (bytes.length!==length) throw new Error('RUNPOD_ARTIFACT_METADATA_MISMATCH');
  return {bytes,size_bytes:expected.size_bytes,sha256:expected.sha256,offset,next_offset:offset+length,
    eof:offset+length===expected.size_bytes};
}

function kaggleCacheKeyParts(key) {
  if (typeof key !== 'string') throw new Error('CACHE_INVALID');
  const match=/^kaggle-cache\/([a-f0-9]{32})\/([a-f0-9]{64})\/([a-f0-9]{32})\/(0|[1-9][0-9]{0,3})$/.exec(key);
  if (!match || Number(match[4]) >= 1200) throw new Error('CACHE_INVALID');
  return {binding:match[2],generation:match[3],page:match[4]};
}

// R2 access remains centralized here; callers own the D1 lifecycle fence.
export async function getKaggleCacheObject(env,key) {
  kaggleCacheKeyParts(key);
  if (typeof env?.BUCKET?.get !== 'function') throw new Error('CACHE_INVALID');
  return env.BUCKET.get(key);
}
export async function putKaggleCacheObject(env,key,bytes,metadata) {
  const parts=kaggleCacheKeyParts(key);
  if (typeof env?.BUCKET?.put !== 'function' || !(bytes instanceof Uint8Array) ||
      bytes.length < 1 || bytes.length > KAGGLE_ARTIFACT_PAGE_BYTES || !metadata ||
      Object.keys(metadata).sort().join(',') !== 'binding,generation,page,sha256' ||
      metadata.binding !== parts.binding || metadata.generation !== parts.generation || metadata.page !== parts.page ||
      !/^[a-f0-9]{64}$/.test(metadata.sha256 || '')) throw new Error('CACHE_INVALID');
  return env.BUCKET.put(key,bytes,{customMetadata:metadata});
}
export async function deleteKaggleCacheObjects(env,keys) {
  if (typeof env?.BUCKET?.delete !== 'function' || !Array.isArray(keys) || keys.length < 1 || keys.length > 64)
    throw new Error('CACHE_INVALID');
  for (const key of keys) kaggleCacheKeyParts(key);
  return env.BUCKET.delete(keys);
}

function base64(bytes) {
  let binary = "";
  for (let start = 0; start < bytes.length; start += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(start, start + 0x8000));
  }
  return btoa(binary);
}

function artifactKey(runId, digest, artifactId = RUN_ARTIFACT_ID) {
  return `runs/${runId}/${digest}/${artifactId}`;
}

export function runArtifactBytes(resultJson) {
  if (typeof resultJson !== "string") throw new Error("RUN_ARTIFACT_CONTENT_INVALID");
  return new TextEncoder().encode(resultJson);
}

/** Shared immutable R2 write boundary for provider-owned run artifacts. */
export async function putVerifiedRunArtifactObject(env, { key, bytes, metadata }) {
  if (!env?.BUCKET || typeof env.BUCKET.put !== "function" || !(bytes instanceof Uint8Array) ||
      bytes.byteLength < 1 || bytes.byteLength > GOOGLE_COLAB_MAX_ARTIFACT_BYTES ||
      typeof key !== "string" || !/^colab\/runs\/[0-9a-f]{32}\/[0-9a-f]{64}\/artifact-[0-9]{2}$/.test(key) ||
      !metadata || typeof metadata !== "object" || Array.isArray(metadata) ||
      !/^[0-9a-f]{32}$/.test(metadata.run_id || "") || typeof metadata.owner_id !== "string" ||
      !/^[0-9a-f]{64}$/.test(metadata.plan_fingerprint || "") ||
      !/^artifact-[0-9]{2}$/.test(metadata.artifact_id || "") ||
      !/^[0-9a-f]{64}$/.test(metadata.sha256 || "") || await sha256Hex(bytes) !== metadata.sha256) {
    throw new Error("RUN_ARTIFACT_OBJECT_INVALID");
  }
  await env.BUCKET.put(key, bytes, { customMetadata: { run_id: metadata.run_id, owner_id: metadata.owner_id,
    plan_fingerprint: metadata.plan_fingerprint, artifact_id: metadata.artifact_id, sha256: metadata.sha256 } });
}

/** Bounded chunk read with owner/plan metadata binding and a full-object checksum check. */
export async function readVerifiedRunArtifactObjectChunk(env, { key, expected, offset, maxBytes }) {
  if (!env?.BUCKET || typeof env.BUCKET.get !== "function" ||
      typeof key !== "string" || !/^colab\/runs\/[0-9a-f]{32}\/[0-9a-f]{64}\/artifact-[0-9]{2}$/.test(key) ||
      !expected || typeof expected !== "object" || Array.isArray(expected) ||
      !Number.isSafeInteger(offset) || offset < 0 || !Number.isSafeInteger(maxBytes) || maxBytes < 1 ||
      maxBytes > MAX_EXPERIMENT_ARTIFACT_CHUNK_BYTES ||
      !Number.isSafeInteger(expected.size_bytes) || expected.size_bytes < 1 ||
      expected.size_bytes > GOOGLE_COLAB_MAX_ARTIFACT_BYTES || !/^[0-9a-f]{64}$/.test(expected.sha256 || "")) {
    throw new Error("RUN_ARTIFACT_OBJECT_INVALID");
  }
  const object = await env.BUCKET.get(key);
  if (!object || object.size !== expected.size_bytes || object.customMetadata?.run_id !== expected.run_id ||
      object.customMetadata?.owner_id !== expected.owner_id ||
      object.customMetadata?.plan_fingerprint !== expected.plan_fingerprint ||
      object.customMetadata?.artifact_id !== expected.artifact_id || object.customMetadata?.sha256 !== expected.sha256) {
    throw new Error("ARTIFACT_METADATA_MISMATCH");
  }
  const bytes = new Uint8Array(await object.arrayBuffer());
  if (bytes.byteLength !== expected.size_bytes || await sha256Hex(bytes) !== expected.sha256) {
    throw new Error("ARTIFACT_CHECKSUM_MISMATCH");
  }
  if (offset > bytes.byteLength) throw new Error("ARTIFACT_OFFSET_OUT_OF_RANGE");
  const end = Math.min(bytes.byteLength, offset + maxBytes);
  return { bytes: bytes.subarray(offset, end), size_bytes: bytes.byteLength, next_offset: end,
    eof: end === bytes.byteLength };
}

export async function persistRunResultArtifact(env, { runId, ownerId, sourceSha, planFingerprint, resultJson, now }) {
  if (!env?.DB || !env?.BUCKET || typeof env.BUCKET.put !== "function" ||
      !/^[0-9a-f]{32}$/.test(runId || "") || typeof ownerId !== "string" || ownerId.length < 1 || ownerId.length > 256 ||
      !/^[0-9a-f]{40}$/.test(sourceSha || "") || !/^[0-9a-f]{64}$/.test(planFingerprint || "") ||
      !Number.isSafeInteger(now)) throw new Error("RUN_ARTIFACT_STORAGE_UNAVAILABLE");
  const bytes = runArtifactBytes(resultJson);
  if (bytes.byteLength < 1 || bytes.byteLength > RUN_ARTIFACT_MAX_BYTES) throw new Error("RUN_ARTIFACT_TOO_LARGE");
  const digest = await sha256Hex(bytes);
  const key = artifactKey(runId, digest);
  await env.BUCKET.put(key, bytes, { customMetadata: {
    run_id: runId, sha256: digest, plan_fingerprint: planFingerprint, source_sha: sourceSha,
  } });
  const finalized = await env.DB.prepare(`UPDATE runs SET state='succeeded', result_json=?, result_artifact_id=?, result_artifact_sha256=?,
      result_artifact_size=?, failure_code=NULL, cleanup_state='confirmed', updated_at=?
    WHERE id=? AND owner_id=? AND state IN ('queued','running') AND cancel_requested=0`)
    .bind(resultJson, RUN_ARTIFACT_ID, digest, bytes.byteLength, now, runId, ownerId).run();
  if (finalized?.meta?.changes === 1) return { artifact_id: RUN_ARTIFACT_ID, sha256: digest, size_bytes: bytes.byteLength };

  // Cancellation can win after the immutable object write but before D1
  // finalization. Delete only after a read proves success did not win.
  const latest = await env.DB.prepare("SELECT state, cancel_requested FROM runs WHERE id=? AND owner_id=?")
    .bind(runId, ownerId).first();
  if (latest && latest.state !== "succeeded" && (latest.state === "cancelled" || latest.cancel_requested === 1)) {
    await env.BUCKET.delete(key);
  }
  return null;
}

export async function readRunResultArtifact(env, ownerId, args) {
  if (!env?.BUCKET || typeof env.BUCKET.get !== "function") return {
    schema_version: 2, status: "blocked", human_summary: "Artifact storage is not configured.",
    machine_state: { run_id: args.run_id }, next_allowed_actions: ["experiment_status"],
    blocking_reason: "ARTIFACT_STORAGE_NOT_CONFIGURED",
  };
  if (!Number.isSafeInteger(args.offset) || args.offset < 0 || !Number.isSafeInteger(args.max_bytes) ||
      args.max_bytes < 1 || args.max_bytes > RUN_ARTIFACT_MAX_BYTES) throw new Error("INVALID_ARGUMENTS");
  const row = await env.DB.prepare(`SELECT r.id, r.state, r.result_artifact_id, r.result_artifact_sha256, r.result_artifact_size,
      p.fingerprint, p.source_sha
    FROM runs r JOIN plans p ON p.id=r.plan_id WHERE r.id = ? AND r.owner_id = ?`)
    .bind(args.run_id, ownerId).first();
  if (!row) throw new Error("RUN_NOT_FOUND");
  if (row.state !== "succeeded" || typeof row.result_artifact_id !== "string" ||
      typeof row.result_artifact_sha256 !== "string" || !/^[0-9a-f]{64}$/.test(row.result_artifact_sha256) ||
      !Number.isSafeInteger(row.result_artifact_size) || row.result_artifact_size < 1 ||
      row.result_artifact_size > RUN_ARTIFACT_MAX_BYTES) {
    return { schema_version: 2, status: "blocked", human_summary: "Artifact is not ready for this run.",
      machine_state: { run_id: args.run_id, state: row.state }, next_allowed_actions: ["experiment_status"],
      blocking_reason: "ARTIFACT_NOT_READY" };
  }
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(row.result_artifact_id) ||
      row.result_artifact_id !== args.artifact_id) return { schema_version: 2, status: "blocked",
    human_summary: "Artifact is not ready for this run.", machine_state: { run_id: args.run_id, state: row.state },
    next_allowed_actions: ["experiment_status"], blocking_reason: "ARTIFACT_NOT_READY" };
  const object = await env.BUCKET.get(artifactKey(args.run_id, row.result_artifact_sha256, row.result_artifact_id));
  if (!object || object.size !== row.result_artifact_size || object.customMetadata?.run_id !== args.run_id ||
      object.customMetadata?.sha256 !== row.result_artifact_sha256 ||
      object.customMetadata?.plan_fingerprint !== row.fingerprint || object.customMetadata?.source_sha !== row.source_sha) {
    throw new Error("ARTIFACT_METADATA_MISMATCH");
  }
  const bytes = new Uint8Array(await object.arrayBuffer());
  if (bytes.length !== row.result_artifact_size || await sha256Hex(bytes) !== row.result_artifact_sha256) {
    throw new Error("ARTIFACT_CHECKSUM_MISMATCH");
  }
  if (args.offset > bytes.length) throw new Error("ARTIFACT_OFFSET_OUT_OF_RANGE");
  const end = Math.min(bytes.length, args.offset + args.max_bytes);
  return { schema_version: 2, status: "ok", human_summary: "Artifact chunk retrieved and verified.",
    machine_state: { run_id: args.run_id, artifact_id: row.result_artifact_id, sha256: row.result_artifact_sha256,
      size_bytes: bytes.length, offset: args.offset, next_offset: end, eof: end === bytes.length,
      encoding: "base64", data: base64(bytes.subarray(args.offset, end)) },
    next_allowed_actions: [], blocking_reason: null };
}

export { RUN_ARTIFACT_ID, RUN_ARTIFACT_MAX_BYTES };
