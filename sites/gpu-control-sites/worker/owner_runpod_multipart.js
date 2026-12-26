import {runpodInputTables,RUNPOD_PART_BYTES,RUNPOD_MAX_PARTS,RUNPOD_SOURCE_BYTES} from './owner_runpod_input_limits.js';
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';

export {RUNPOD_PART_BYTES};
const hex64=x=>typeof x==='string' && /^[a-f0-9]{64}$/.test(x);
const hex32=x=>typeof x==='string' && /^[a-f0-9]{32}$/.test(x);
const objectKey=(run,worker,kind,sha)=>`runpod/inputs/${run}/${worker}/${kind}/${sha}`;

/** Owner-bound, one-shot R2 multipart staging. A lost create, part, or
 * completion response stays uncertain; none may trigger a second upload. */
export async function beginOwnerRunpodMultipart(env,{owner,runId,planFingerprint,workerPlan,workerFingerprint,
  ownerBindingSha256,kind,sha256,sizeBytes,now,largeInputs=false}) {
  const tables=runpodInputTables(largeInputs);
  const limit=kind==='source'?RUNPOD_SOURCE_BYTES:tables.archive;
  if (!env?.DB || typeof env?.BUCKET?.createMultipartUpload!=='function' || typeof owner!=='string' || !owner ||
      !hex32(runId) || !hex64(planFingerprint) || !hex64(workerFingerprint) || !hex64(ownerBindingSha256) ||
      !hex64(sha256) || !['source','wheelhouse'].includes(kind) || !Number.isSafeInteger(sizeBytes) ||
      sizeBytes<1 || sizeBytes>limit || !Number.isSafeInteger(now) || now<0 || !workerPlan ||
      workerPlan.run_id!==runId || workerPlan.owner_binding_sha256!==ownerBindingSha256 ||
      kind==='source' && workerPlan.source_sha256!==sha256 ||
      await sha256Hex(canonicalJson(workerPlan))!==workerFingerprint) throw new Error('RUNPOD_MULTIPART_INVALID');
  const input=await env.DB.prepare(`INSERT INTO ${tables.inputs}
    (plan_id,owner_id,plan_fingerprint,worker_fingerprint,kind,sha256,size_bytes,state,created_at)
    SELECT c.plan_id,c.owner_id,c.plan_fingerprint,c.worker_fingerprint,?,?,?,'uploading',?
      FROM owner_runpod_execution_claims c JOIN training_plans p ON p.id=c.plan_id AND p.owner_id=c.owner_id
        AND p.fingerprint=c.plan_fingerprint WHERE c.plan_id=? AND c.owner_id=? AND c.plan_fingerprint=?
        AND c.worker_fingerprint=? AND c.owner_binding_sha256=? AND c.claimed_at IS NULL
        AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL AND p.dispatch_rejection IS NULL
        AND p.provider_result_json IS NULL AND p.cleanup_confirmed_at IS NULL AND json_valid(p.plan_json)
        AND json_extract(p.plan_json,'$.provider')='runpod_gpu'
        AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
    ON CONFLICT(plan_id,kind) DO NOTHING RETURNING plan_id`)
    .bind(kind,sha256,sizeBytes,now,runId,owner,planFingerprint,workerFingerprint,ownerBindingSha256).first();
  if (!input) return {state:'uncertain'};
  const count=Math.ceil(sizeBytes/RUNPOD_PART_BYTES);
  const fenced=await env.DB.prepare(`INSERT INTO ${tables.uploads}
    (plan_id,kind,owner_id,plan_fingerprint,worker_fingerprint,sha256,size_bytes,part_size,part_count,state,created_at)
    VALUES(?,?,?,?,?,?,?,?,?,'creating',?) ON CONFLICT(plan_id,kind) DO NOTHING RETURNING plan_id`)
    .bind(runId,kind,owner,planFingerprint,workerFingerprint,sha256,sizeBytes,RUNPOD_PART_BYTES,count,now).first();
  if (!fenced) return {state:'uncertain'};
  const key=objectKey(runId,workerFingerprint,kind,sha256);
  const upload=await env.BUCKET.createMultipartUpload(key,{customMetadata:{run_id:runId,
    worker_fingerprint:workerFingerprint,kind,sha256}});
  if (!upload || typeof upload.uploadId!=='string' || !upload.uploadId || upload.uploadId.length>1024)
    return {state:'uncertain'};
  const saved=await env.DB.prepare(`UPDATE ${tables.uploads} SET state='uploading',upload_id=?
    WHERE plan_id=? AND kind=? AND owner_id=? AND plan_fingerprint=? AND worker_fingerprint=? AND sha256=?
      AND state='creating' AND upload_id IS NULL RETURNING plan_id`)
    .bind(upload.uploadId,runId,kind,owner,planFingerprint,workerFingerprint,sha256).first();
  return saved?{state:'uploading',part_count:count}:{state:'uncertain'};
}

/** Upload exactly one signed part; a reserved part is never overwritten. */
export async function putOwnerRunpodMultipartPart(env,{owner,runId,planFingerprint,workerFingerprint,
  kind,sha256,partNumber,partSha256,bytes,sizeBytes,largeInputs=false}) {
  const tables=runpodInputTables(largeInputs);
  if (!env?.DB || typeof env?.BUCKET?.resumeMultipartUpload!=='function' || typeof owner!=='string' || !owner ||
      !hex32(runId) || !hex64(planFingerprint) || !hex64(workerFingerprint) || !hex64(sha256) ||
      !hex64(partSha256) || !['source','wheelhouse'].includes(kind) || !Number.isSafeInteger(partNumber) ||
      !(bytes instanceof Uint8Array) || bytes.length<1 || bytes.length>RUNPOD_PART_BYTES ||
      await sha256Hex(bytes)!==partSha256) throw new Error('RUNPOD_MULTIPART_INVALID');
  const row=await env.DB.prepare(`SELECT u.* FROM ${tables.uploads} u
    JOIN training_plans p ON p.id=u.plan_id AND p.owner_id=u.owner_id AND p.fingerprint=u.plan_fingerprint
    JOIN owner_runpod_execution_claims c ON c.plan_id=u.plan_id AND c.owner_id=u.owner_id
      AND c.plan_fingerprint=u.plan_fingerprint AND c.worker_fingerprint=u.worker_fingerprint
    WHERE u.plan_id=? AND u.owner_id=? AND u.plan_fingerprint=? AND u.worker_fingerprint=? AND u.kind=? AND u.sha256=?
      AND u.state='uploading' AND c.claimed_at IS NULL AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL
      AND p.provider_result_json IS NULL AND p.cleanup_confirmed_at IS NULL AND p.dispatch_rejection IS NULL`)
    .bind(runId,owner,planFingerprint,workerFingerprint,kind,sha256).first();
  if (!row || (sizeBytes!==undefined && row.size_bytes!==sizeBytes) || typeof row.upload_id!=='string' || partNumber<1 || partNumber>row.part_count ||
      bytes.length!==Math.min(RUNPOD_PART_BYTES,row.size_bytes-(partNumber-1)*RUNPOD_PART_BYTES))
    return {state:'uncertain'};
  const claim=await env.DB.prepare(`INSERT INTO ${tables.parts}
    (plan_id,kind,part_number,sha256,size_bytes,state) VALUES(?,?,?,?,?,'uploading')
    ON CONFLICT(plan_id,kind,part_number) DO NOTHING RETURNING plan_id`)
    .bind(runId,kind,partNumber,partSha256,bytes.length).first();
  if (!claim) return {state:'uncertain'};
  const upload=env.BUCKET.resumeMultipartUpload(objectKey(runId,workerFingerprint,kind,sha256),row.upload_id);
  const part=await upload.uploadPart(partNumber,bytes);
  if (!part || part.partNumber!==partNumber || typeof part.etag!=='string' || !part.etag || part.etag.length>1024)
    return {state:'uncertain'};
  const saved=await env.DB.prepare(`UPDATE ${tables.parts} SET state='ready',etag=?
    WHERE plan_id=? AND kind=? AND part_number=? AND sha256=? AND size_bytes=? AND state='uploading' RETURNING plan_id`)
    .bind(part.etag,runId,kind,partNumber,partSha256,bytes.length).first();
  return saved?{state:'ready',part_number:partNumber}:{state:'uncertain'};
}

/** Complete only a full ordered, bound set. The worker independently hashes
 * the assembled object against the staged full SHA-256 before execution. */
export async function completeOwnerRunpodMultipart(env,{owner,runId,planFingerprint,workerFingerprint,kind,sha256,sizeBytes,largeInputs=false}) {
  const tables=runpodInputTables(largeInputs);
  if (!env?.DB || typeof env?.BUCKET?.resumeMultipartUpload!=='function' || typeof owner!=='string' || !owner ||
      !hex32(runId) || !hex64(planFingerprint) || !hex64(workerFingerprint) || !hex64(sha256) ||
      !['source','wheelhouse'].includes(kind)) throw new Error('RUNPOD_MULTIPART_INVALID');
  const row=await env.DB.prepare(`SELECT u.* FROM ${tables.uploads} u
    JOIN training_plans p ON p.id=u.plan_id AND p.owner_id=u.owner_id AND p.fingerprint=u.plan_fingerprint
    JOIN owner_runpod_execution_claims c ON c.plan_id=u.plan_id AND c.owner_id=u.owner_id
      AND c.plan_fingerprint=u.plan_fingerprint AND c.worker_fingerprint=u.worker_fingerprint
    WHERE u.plan_id=? AND u.owner_id=? AND u.plan_fingerprint=? AND u.worker_fingerprint=? AND u.kind=? AND u.sha256=?
      AND u.state='uploading' AND c.claimed_at IS NULL AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL
      AND p.provider_result_json IS NULL AND p.cleanup_confirmed_at IS NULL AND p.dispatch_rejection IS NULL`)
    .bind(runId,owner,planFingerprint,workerFingerprint,kind,sha256).first();
  if (!row || (sizeBytes!==undefined && row.size_bytes!==sizeBytes) || typeof row.upload_id!=='string' || !row.upload_id) return {state:'uncertain'};
  const results=await env.DB.prepare(`SELECT part_number,etag,size_bytes,state FROM ${tables.parts}
    WHERE plan_id=? AND kind=? ORDER BY part_number LIMIT ${RUNPOD_MAX_PARTS+1}`).bind(runId,kind).all();
  const parts=results?.results;
  if (!Array.isArray(parts) || parts.length!==row.part_count || parts.some((part,index)=>
      part.part_number!==index+1 || part.state!=='ready' || typeof part.etag!=='string' || !part.etag ||
      part.size_bytes!==Math.min(RUNPOD_PART_BYTES,row.size_bytes-index*RUNPOD_PART_BYTES))) return {state:'uncertain'};
  const claim=await env.DB.prepare(`UPDATE ${tables.uploads} SET state='completing'
    WHERE plan_id=? AND kind=? AND owner_id=? AND plan_fingerprint=? AND worker_fingerprint=? AND sha256=?
      AND state='uploading' AND upload_id=? AND EXISTS (SELECT 1 FROM training_plans p
        JOIN owner_runpod_execution_claims c ON c.plan_id=p.id AND c.owner_id=p.owner_id AND c.plan_fingerprint=p.fingerprint
        WHERE p.id=${tables.uploads}.plan_id AND p.owner_id=${tables.uploads}.owner_id
          AND p.fingerprint=${tables.uploads}.plan_fingerprint AND c.worker_fingerprint=${tables.uploads}.worker_fingerprint
          AND c.claimed_at IS NULL AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL
          AND p.dispatch_rejection IS NULL AND p.provider_result_json IS NULL AND p.cleanup_confirmed_at IS NULL)
      AND (SELECT COUNT(*) FROM ${tables.parts} q WHERE q.plan_id=${tables.uploads}.plan_id
        AND q.kind=${tables.uploads}.kind AND q.state='ready')=part_count RETURNING plan_id`)
    .bind(runId,kind,owner,planFingerprint,workerFingerprint,sha256,row.upload_id).first();
  if (!claim) return {state:'uncertain'};
  const key=objectKey(runId,workerFingerprint,kind,sha256);
  const upload=env.BUCKET.resumeMultipartUpload(key,row.upload_id);
  const object=await upload.complete(parts.map(part=>({partNumber:part.part_number,etag:part.etag})));
  if (!object || object.size!==row.size_bytes || object.customMetadata?.run_id!==runId ||
      object.customMetadata?.worker_fingerprint!==workerFingerprint || object.customMetadata?.kind!==kind ||
      object.customMetadata?.sha256!==sha256) return {state:'uncertain'};
  const saved=await env.DB.prepare(`UPDATE ${tables.inputs} SET state='ready' WHERE plan_id=? AND owner_id=?
    AND plan_fingerprint=? AND worker_fingerprint=? AND kind=? AND sha256=? AND size_bytes=? AND state='uploading'
    AND EXISTS (SELECT 1 FROM ${tables.uploads} u WHERE u.plan_id=${tables.inputs}.plan_id
      AND u.kind=${tables.inputs}.kind AND u.owner_id=${tables.inputs}.owner_id AND u.state='completing') RETURNING plan_id`)
    .bind(runId,owner,planFingerprint,workerFingerprint,kind,sha256,row.size_bytes).first();
  if (!saved) return {state:'uncertain'};
  await env.DB.prepare(`UPDATE ${tables.uploads} SET state='ready' WHERE plan_id=? AND kind=?
    AND owner_id=? AND plan_fingerprint=? AND worker_fingerprint=? AND sha256=? AND state='completing'`)
    .bind(runId,kind,owner,planFingerprint,workerFingerprint,sha256).run();
  return {state:'ready',kind,sha256,size_bytes:row.size_bytes};
}
