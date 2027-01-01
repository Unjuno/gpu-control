import {runpodInputTables} from './owner_runpod_input_limits.js';
import { loadOwnerRunpodClaimCredential } from './owner_runpod_claim_credentials.js';
import { stageOwnerRunpodInput } from './owner_runpod_input_stage.js';

const H32=/^[a-f0-9]{32}$/,H64=/^[a-f0-9]{64}$/;

/** Trusted staging worker uploads one owner-bound input; never an MCP tool. */
export async function handleOwnerRunpodStage(request,env,now=Math.floor(Date.now()/1000)) {
  const reply=(status,value={accepted:false})=>new Response(JSON.stringify(value),{status,headers:{
    'content-type':'application/json; charset=utf-8','cache-control':'no-store','x-content-type-options':'nosniff'}});
  if (env.OWNER_RUNPOD_STAGE_ENABLED!=='true') return new Response(null,{status:404});
  if (request.method!=='POST' || (request.headers.get('content-type')||'').split(';',1)[0].trim().toLowerCase()!=='application/octet-stream')
    return reply(403);
  let binding;
  try {
    const raw=request.headers.get('x-gpu-control-stage');
    if (!raw || raw.length>32768 || !/^[A-Za-z0-9_-]+$/.test(raw)) return reply(403);
    const decoded=atob(raw.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-raw.length%4)%4));
    const bytes=Uint8Array.from(decoded,c=>c.charCodeAt(0));
    const body=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
    if (!body || typeof body!=='object' || Array.isArray(body) ||
        Object.keys(body).sort().join(',')!=='issued_at,kind,owner_binding_sha256,run_id,sha256,signature,size_bytes,worker_fingerprint,worker_plan' ||
        !H32.test(body.run_id||'') || !H64.test(body.worker_fingerprint||'') || !H64.test(body.owner_binding_sha256||'') ||
        !H64.test(body.sha256||'') || !H64.test(body.signature||'') || !['source','wheelhouse'].includes(body.kind) ||
        !Number.isSafeInteger(body.size_bytes) || body.size_bytes<1 || body.size_bytes>runpodInputTables(false).archive ||
        !Number.isSafeInteger(body.issued_at) || Math.abs(now-body.issued_at)>60 ||
        request.headers.get('content-length')!==String(body.size_bytes) || !request.body) return reply(403);
    binding=await loadOwnerRunpodClaimCredential(env.DB,body.run_id,env.RUNPOD_STATE_KEY_B64,now);
    if (!binding || !(binding.key instanceof Uint8Array) || binding.key.length!==32) return reply(403);
    const message=['gpu-control/runpod-owner-stage/v1',body.run_id,body.worker_fingerprint,body.owner_binding_sha256,
      body.kind,String(body.size_bytes),body.sha256,String(body.issued_at)].join('\n');
    const key=await crypto.subtle.importKey('raw',binding.key,{name:'HMAC',hash:'SHA-256'},false,['verify']);
    const signature=Uint8Array.from(body.signature.match(/../g),x=>parseInt(x,16));
    if (!await crypto.subtle.verify('HMAC',key,signature,new TextEncoder().encode(message))) return reply(403);
    const staged=await stageOwnerRunpodInput(env,{owner:binding.owner,runId:body.run_id,
      planFingerprint:binding.planFingerprint,workerPlan:body.worker_plan,workerFingerprint:body.worker_fingerprint,
      ownerBindingSha256:body.owner_binding_sha256,kind:body.kind,sha256:body.sha256,sizeBytes:body.size_bytes,
      body:request.body,now,largeInputs:binding.largeInputs});
    return reply(200,{accepted:true,kind:staged.kind,sha256:staged.sha256,size_bytes:staged.size_bytes});
  } catch {return reply(503);}
  finally {if (binding?.key instanceof Uint8Array) binding.key.fill(0);}
}
