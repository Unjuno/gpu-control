import { readJsonRequest } from './http_request_body.js';
import { authenticateOwnerRunpodClaim } from './owner_runpod_claim_protocol.js';
import { loadOwnerRunpodClaimCredential } from './owner_runpod_claim_credentials.js';

/** Fixed owner-worker callback. It never accepts owner identity from a client. */
export async function handleOwnerRunpodClaim(request, env, now=Math.floor(Date.now()/1000)) {
  const response=(accepted,status)=>new Response(JSON.stringify({accepted}),{status,headers:{
    'content-type':'application/json; charset=utf-8','cache-control':'no-store','x-content-type-options':'nosniff'}});
  if (env.OWNER_RUNPOD_CLAIM_ENDPOINT_ENABLED !== 'true') return new Response(null,{status:404});
  if (request.method !== 'POST' || (request.headers.get('content-type') || '').split(';',1)[0].trim().toLowerCase() !== 'application/json')
    return response(false,403);
  try {
    const body=await readJsonRequest(request,1024);
    const result=await authenticateOwnerRunpodClaim(env.DB,body,now,
      runId=>loadOwnerRunpodClaimCredential(env.DB,runId,env.RUNPOD_STATE_KEY_B64,now));
    return result.accepted ? response(true,200) : response(false,403);
  } catch { return response(false,403); }
}
