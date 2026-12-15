import { readJsonRequest } from './http_request_body.js';
import { loadOwnerRunpodControlCredential } from './owner_runpod_claim_credentials.js';

const H32=/^[a-f0-9]{32}$/;
const H64=/^[a-f0-9]{64}$/;

/** A claimed worker may learn only whether its own run should stop. */
export async function handleOwnerRunpodControl(request,env,now=Math.floor(Date.now()/1000)) {
  const response=(value,status)=>new Response(JSON.stringify(value),{status,headers:{
    'content-type':'application/json; charset=utf-8','cache-control':'no-store','x-content-type-options':'nosniff'}});
  if (env.OWNER_RUNPOD_CLAIM_ENDPOINT_ENABLED!=='true') return new Response(null,{status:404});
  if (request.method!=='POST' || (request.headers.get('content-type')||'').split(';',1)[0].trim().toLowerCase()!=='application/json')
    return response({stop:true},403);
  let binding;
  try {
    const b=await readJsonRequest(request,1024);
    if (!b || typeof b!=='object' || Array.isArray(b) ||
        Object.keys(b).sort().join(',')!=='issued_at,owner_binding_sha256,run_id,signature,worker_fingerprint' ||
        !H32.test(b.run_id||'') || !H64.test(b.worker_fingerprint||'') || !H64.test(b.owner_binding_sha256||'') ||
        !H64.test(b.signature||'') || !Number.isSafeInteger(b.issued_at) || Math.abs(now-b.issued_at)>60)
      return response({stop:true},403);
    binding=await loadOwnerRunpodControlCredential(env.DB,b.run_id,env.RUNPOD_STATE_KEY_B64,now);
    if (!binding || !(binding.key instanceof Uint8Array) || binding.key.length!==32) return response({stop:true},403);
    const message=['gpu-control/runpod-owner-control/v1',b.run_id,b.worker_fingerprint,b.owner_binding_sha256,String(b.issued_at)].join('\n');
    const key=await crypto.subtle.importKey('raw',binding.key,{name:'HMAC',hash:'SHA-256'},false,['verify']);
    const sig=Uint8Array.from(b.signature.match(/../g),x=>parseInt(x,16));
    if (!await crypto.subtle.verify('HMAC',key,sig,new TextEncoder().encode(message))) return response({stop:true},403);
    const row=await env.DB.prepare(`SELECT p.cancelled_at,p.cancel_requested_at,p.dispatch_rejection,p.provider_result_json,p.cleanup_confirmed_at
      FROM owner_runpod_execution_claims c JOIN training_plans p
        ON p.id=c.plan_id AND p.owner_id=c.owner_id AND p.fingerprint=c.plan_fingerprint
      WHERE c.plan_id=? AND c.owner_id=? AND c.plan_fingerprint=? AND c.worker_fingerprint=?
        AND c.owner_binding_sha256=? AND c.claimed_at IS NOT NULL`)
      .bind(b.run_id,binding.owner,binding.planFingerprint,b.worker_fingerprint,b.owner_binding_sha256).first();
    return row ? response({stop:row.cancelled_at!==null || row.cancel_requested_at!==null || row.dispatch_rejection!==null ||
      row.provider_result_json!==null || row.cleanup_confirmed_at!==null},200) : response({stop:true},403);
  } catch {return response({stop:true},503);}
  finally {if (binding?.key instanceof Uint8Array) binding.key.fill(0);}
}
