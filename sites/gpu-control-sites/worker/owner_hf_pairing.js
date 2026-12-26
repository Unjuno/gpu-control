import { readJsonRequest } from './http_request_body.js';
import { HF_EVALUATOR_DIGEST } from './owner_hf_submit.js';

// Private Space startup check. This domain admits no run ID, budget, owner or
// provider operation. It never reads the journal or creates an execution grant.
export async function checkHfPairing(request,env,now=Math.floor(Date.now()/1000)) {
  const reply=status=>new Response(null,{status,headers:{'Cache-Control':'no-store'}});
  if(request.method!=='POST' || request.headers.get('content-type')!=='application/json' ||
     typeof env.OWNER_HF_CLAIM_KEY_B64!=='string') return reply(404);
  try {
    const p=await readJsonRequest(request,512);
    if(!p || Object.keys(p).sort().join(',')!=='digest,issued_at,nonce,signature' ||
       p.digest!==HF_EVALUATOR_DIGEST || !Number.isSafeInteger(p.issued_at) || Math.abs(p.issued_at-now)>30 ||
       typeof p.nonce!=='string' || !/^[0-9a-f]{32}$/.test(p.nonce) ||
       typeof p.signature!=='string' || !/^[0-9a-f]{64}$/.test(p.signature)) return reply(403);
    const raw=Uint8Array.from(atob(env.OWNER_HF_CLAIM_KEY_B64),c=>c.charCodeAt(0));
    if(raw.length!==32) return reply(403);
    const key=await crypto.subtle.importKey('raw',raw,{name:'HMAC',hash:'SHA-256'},false,['verify']);
    raw.fill(0);
    const message=['gpu-control/hf-pair/v1',p.digest,p.nonce,String(p.issued_at)].join('\n');
    const signature=Uint8Array.from(p.signature.match(/../g),x=>parseInt(x,16));
    return reply(await crypto.subtle.verify('HMAC',key,signature,new TextEncoder().encode(message))?204:403);
  } catch {return reply(403);}
}
