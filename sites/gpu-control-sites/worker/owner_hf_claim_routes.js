import {readJsonRequest} from './http_request_body.js';
import {claimOwnerHfExecution} from './owner_hf_execution_context.js';
import {trainingControlPlaneSha} from './training_security_configuration.js';
import {HF_EVALUATOR_DIGEST} from './training_prepare.js';

// Only the trusted evaluator parent may consume a previously dispatched plan.
// This route cannot prepare, authorize, submit, or return a repository or key.
export async function handleOwnerHfClaim(request,env,now=Math.floor(Date.now()/1000)) {
  if (env.OWNER_HF_CLAIM_ENABLED!=='true') return new Response(null,{status:404});
  const reply=accepted=>Response.json({accepted},{status:accepted?200:403,headers:{'cache-control':'no-store'}});
  try {
    if (request.method!=='POST'||request.headers.get('content-type')!=='application/json'||
        env.OWNER_HF_RESULT_READ_ENABLED!=='true'||typeof env.OWNER_HF_CLAIM_KEY_B64!=='string') return reply(false);
    const b=await readJsonRequest(request,1024);
    if (!b || Object.keys(b).sort().join(',')!=='fingerprint,issued_at,revision,run_id,signature' ||
        !Number.isSafeInteger(b.issued_at)||Math.abs(b.issued_at-now)>30 ||
        ![b.run_id,b.fingerprint,b.revision,b.signature].every(x=>typeof x==='string') ||
        !/^[a-f0-9]{32}$/.test(b.run_id)||!/^[a-f0-9]{64}$/.test(b.fingerprint)||
        !/^[a-f0-9]{64}$/.test(b.signature)||!/^[a-f0-9]{40}$/.test(b.revision)||
        b.revision!==env.OWNER_HF_EXPECTED_SPACE_REVISION) return reply(false);
    const raw=Uint8Array.from(atob(env.OWNER_HF_CLAIM_KEY_B64),c=>c.charCodeAt(0));
    if(raw.length!==32) return reply(false);
    const key=await crypto.subtle.importKey('raw',raw,{name:'HMAC',hash:'SHA-256'},false,['verify']);
    raw.fill(0);
    const message=['gpu-control/hf-eval-claim/v1',b.run_id,b.fingerprint,b.revision,String(b.issued_at)].join('\n');
    const signature=Uint8Array.from(b.signature.match(/../g),x=>parseInt(x,16));
    if(!await crypto.subtle.verify('HMAC',key,signature,new TextEncoder().encode(message))) return reply(false);
    const row=await env.DB.prepare(`SELECT owner_id FROM training_plans WHERE id=? AND fingerprint=?
      AND json_extract(plan_json,'$.control_plane_sha')=? AND json_extract(plan_json,'$.image_digest')=?`)
      .bind(b.run_id,b.fingerprint,trainingControlPlaneSha(env),HF_EVALUATOR_DIGEST).first();
    return reply(Boolean(row)&&await claimOwnerHfExecution(env.DB,row.owner_id,b.run_id,b.fingerprint,b.revision,now));
  } catch { return reply(false); }
}
