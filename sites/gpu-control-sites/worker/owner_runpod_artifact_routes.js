import { loadOwnerRunpodClaimCredential } from './owner_runpod_claim_credentials.js';
import { putOwnerRunpodArtifactStream } from './run_artifacts.js';
import { sha256Hex } from './sha256.js';

const HEX32=/^[a-f0-9]{32}$/;
const HEX64=/^[a-f0-9]{64}$/;
function validPath(path) {
  return typeof path==='string' && path.length>=1 && path.length<=240 && !path.startsWith('/') &&
    path.split('/').every(p=>p!=='.' && p!=='..' && /^[A-Za-z0-9_.-]+$/.test(p)) &&
    (path==='metrics.json' || /(^|\/)(checkpoint|checkpoints)(\/|$)/i.test(path) ||
      path.startsWith('artifacts/') && path.split('/').length>=2);
}
function metadata(request,now) {
  const raw=request.headers.get('x-gpu-control-artifact');
  if (!raw || raw.length>2048 || !/^[A-Za-z0-9_-]+$/.test(raw)) throw new Error('INVALID');
  const json=atob(raw.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-raw.length%4)%4));
  const body=JSON.parse(json);
  if (!body || typeof body!=='object' || Array.isArray(body) ||
      Object.keys(body).sort().join(',')!=='issued_at,owner_binding_sha256,path,run_id,sha256,signature,size_bytes,worker_fingerprint' ||
      !HEX32.test(body.run_id) || !HEX64.test(body.worker_fingerprint) || !HEX64.test(body.owner_binding_sha256) ||
      !HEX64.test(body.sha256) || !HEX64.test(body.signature) || !validPath(body.path) ||
      !Number.isSafeInteger(body.size_bytes) || body.size_bytes<1 || body.size_bytes>1024**3 ||
      !Number.isSafeInteger(body.issued_at) || Math.abs(now-body.issued_at)>60 ||
      request.headers.get('content-length')!==String(body.size_bytes) || !request.body) throw new Error('INVALID');
  return body;
}

/** Authenticated streaming upload; no client-supplied owner or storage key. */
export async function handleOwnerRunpodArtifact(request,env,now=Math.floor(Date.now()/1000)) {
  const response=(value,status)=>new Response(JSON.stringify(value),{status,headers:{
    'content-type':'application/json; charset=utf-8','cache-control':'no-store','x-content-type-options':'nosniff'}});
  if (env.OWNER_RUNPOD_CLAIM_ENDPOINT_ENABLED!=='true') return new Response(null,{status:404});
  if (request.method!=='POST' || (request.headers.get('content-type')||'').split(';',1)[0].trim().toLowerCase()!=='application/octet-stream')
    return response({accepted:false},403);
  let body,binding;
  try {
    body=metadata(request,now);
    binding=await loadOwnerRunpodClaimCredential(env.DB,body.run_id,env.RUNPOD_STATE_KEY_B64,now,{claimed:true});
    if (!binding || !(binding.key instanceof Uint8Array) || binding.key.length!==32) return response({accepted:false},403);
    const message=['gpu-control/runpod-owner-artifact/v1',body.run_id,body.worker_fingerprint,
      body.owner_binding_sha256,body.path,String(body.size_bytes),body.sha256,String(body.issued_at)].join('\n');
    const key=await crypto.subtle.importKey('raw',binding.key,{name:'HMAC',hash:'SHA-256'},false,['verify']);
    const signature=Uint8Array.from(body.signature.match(/../g),x=>parseInt(x,16));
    if (!await crypto.subtle.verify('HMAC',key,signature,new TextEncoder().encode(message))) return response({accepted:false},403);
    const artifactId=await sha256Hex(body.path);
    const reserved=await env.DB.prepare(`INSERT INTO owner_runpod_artifacts
      (plan_id,owner_id,plan_fingerprint,artifact_id,path,sha256,size_bytes,state,created_at)
      SELECT c.plan_id,c.owner_id,c.plan_fingerprint,?,?,?,?,'uploading',? FROM owner_runpod_execution_claims c
      JOIN training_plans p ON p.id=c.plan_id AND p.owner_id=c.owner_id AND p.fingerprint=c.plan_fingerprint
      WHERE c.plan_id=? AND c.owner_id=? AND c.plan_fingerprint=? AND c.worker_fingerprint=?
        AND c.owner_binding_sha256=? AND c.claimed_at IS NOT NULL AND p.dispatch_rejection IS NULL
        AND p.provider_result_json IS NULL AND p.cleanup_confirmed_at IS NULL AND json_valid(p.plan_json)
        AND EXISTS (SELECT 1 FROM json_each(p.plan_json,'$.manifest.outputs')
          WHERE type='text' AND (value=? OR substr(?,1,length(value)+1)=value || '/'))
        AND (SELECT COUNT(*) FROM owner_runpod_artifacts a WHERE a.plan_id=c.plan_id)<16
        AND (SELECT COALESCE(SUM(a.size_bytes),0) FROM owner_runpod_artifacts a WHERE a.plan_id=c.plan_id)+?<=2147483648
      ON CONFLICT(plan_id,artifact_id) DO NOTHING RETURNING artifact_id`).bind(artifactId,body.path,body.sha256,
        body.size_bytes,now,body.run_id,binding.owner,binding.planFingerprint,body.worker_fingerprint,
        body.owner_binding_sha256,body.path,body.path,body.size_bytes).first();
    if (!reserved) return response({accepted:false},403);
    const keyPath=`runpod/runs/${body.run_id}/${body.owner_binding_sha256}/${artifactId}/${body.sha256}`;
    const object=await putOwnerRunpodArtifactStream(env,{key:keyPath,body:request.body,sha256:body.sha256,metadata:{
      run_id:body.run_id,owner_binding_sha256:body.owner_binding_sha256,artifact_id:artifactId,sha256:body.sha256}});
    if (!object || object.size!==body.size_bytes) return response({accepted:false},503);
    const stored=await env.DB.prepare(`UPDATE owner_runpod_artifacts SET state='ready' WHERE plan_id=? AND owner_id=?
      AND plan_fingerprint=? AND artifact_id=? AND path=? AND sha256=? AND size_bytes=? AND state='uploading'
      RETURNING artifact_id`).bind(body.run_id,binding.owner,binding.planFingerprint,artifactId,body.path,body.sha256,body.size_bytes).first();
    if (!stored) return response({accepted:false},503);
    return response({artifact_id:artifactId,size_bytes:body.size_bytes,sha256:body.sha256,durable:true},200);
  } catch { return response({accepted:false},503); }
  finally { if (binding?.key instanceof Uint8Array) binding.key.fill(0); }
}
