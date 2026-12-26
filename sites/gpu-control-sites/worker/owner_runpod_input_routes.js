import {runpodInputTables,RUNPOD_SOURCE_BYTES} from './owner_runpod_input_limits.js';
import { readJsonRequest } from './http_request_body.js';
import { loadOwnerRunpodClaimCredential } from './owner_runpod_claim_credentials.js';
import { getOwnerRunpodInputStream } from './run_artifacts.js';

const H32=/^[a-f0-9]{32}$/;
const H64=/^[a-f0-9]{64}$/;

/** Return only the already staged input belonging to the authenticated claim. */
export async function handleOwnerRunpodInput(request,env,now=Math.floor(Date.now()/1000)) {
  const deny=(status=403)=>new Response(null,{status,headers:{'cache-control':'no-store'}});
  if (env.OWNER_RUNPOD_CLAIM_ENDPOINT_ENABLED!=='true') return deny(404);
  if (request.method!=='POST' || (request.headers.get('content-type')||'').split(';',1)[0].trim().toLowerCase()!=='application/json') return deny();
  let binding;
  try {
    const body=await readJsonRequest(request,1024);
    if (!body || typeof body!=='object' || Array.isArray(body) ||
        Object.keys(body).sort().join(',')!=='issued_at,kind,owner_binding_sha256,run_id,signature,worker_fingerprint' ||
        !H32.test(body.run_id||'') || !H64.test(body.worker_fingerprint||'') || !H64.test(body.owner_binding_sha256||'') ||
        !H64.test(body.signature||'') || !['source','wheelhouse'].includes(body.kind) ||
        !Number.isSafeInteger(body.issued_at) || Math.abs(now-body.issued_at)>60) return deny();
    binding=await loadOwnerRunpodClaimCredential(env.DB,body.run_id,env.RUNPOD_STATE_KEY_B64,now,{claimed:true});
    if (!binding || !(binding.key instanceof Uint8Array) || binding.key.length!==32) return deny();
    const message=['gpu-control/runpod-owner-input/v1',body.run_id,body.worker_fingerprint,
      body.owner_binding_sha256,body.kind,String(body.issued_at)].join('\n');
    const key=await crypto.subtle.importKey('raw',binding.key,{name:'HMAC',hash:'SHA-256'},false,['verify']);
    const signature=Uint8Array.from(body.signature.match(/../g),x=>parseInt(x,16));
    if (!await crypto.subtle.verify('HMAC',key,signature,new TextEncoder().encode(message))) return deny();
    const tables=runpodInputTables(binding.largeInputs);
    const row=await env.DB.prepare(`SELECT i.sha256,i.size_bytes FROM ${tables.inputs} i
      JOIN owner_runpod_execution_claims c ON c.plan_id=i.plan_id AND c.owner_id=i.owner_id
        AND c.plan_fingerprint=i.plan_fingerprint AND c.worker_fingerprint=i.worker_fingerprint
      JOIN training_plans p ON p.id=c.plan_id AND p.owner_id=c.owner_id AND p.fingerprint=c.plan_fingerprint
      WHERE i.plan_id=? AND i.owner_id=? AND i.plan_fingerprint=? AND i.worker_fingerprint=? AND i.kind=?
        AND i.state='ready' AND c.owner_binding_sha256=? AND c.claimed_at IS NOT NULL
        AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL AND p.dispatch_rejection IS NULL
        AND p.provider_result_json IS NULL AND p.cleanup_confirmed_at IS NULL`).bind(body.run_id,binding.owner,
          binding.planFingerprint,body.worker_fingerprint,body.kind,body.owner_binding_sha256).first();
    if (!row || !H64.test(row.sha256||'') || !Number.isSafeInteger(row.size_bytes) || row.size_bytes<1 ||
        row.size_bytes>(body.kind==='source'?RUNPOD_SOURCE_BYTES:tables.archive)) return deny();
    const path=`runpod/inputs/${body.run_id}/${body.worker_fingerprint}/${body.kind}/${row.sha256}`;
    const object=await getOwnerRunpodInputStream(env,path);
    if (!object || object.size!==row.size_bytes || !object.body || object.customMetadata?.run_id!==body.run_id ||
        object.customMetadata?.worker_fingerprint!==body.worker_fingerprint || object.customMetadata?.kind!==body.kind ||
        object.customMetadata?.sha256!==row.sha256) return deny(503);
    return new Response(object.body,{status:200,headers:{'content-type':'application/octet-stream',
      'content-length':String(row.size_bytes),'x-gpu-control-sha256':row.sha256,
      'cache-control':'no-store','x-content-type-options':'nosniff'}});
  } catch {return deny(503);}
  finally {if (binding?.key instanceof Uint8Array) binding.key.fill(0);}
}
