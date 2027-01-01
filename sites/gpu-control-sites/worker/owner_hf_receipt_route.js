import {readJsonRequest} from './http_request_body.js';
import {loadOwnerHfExecutionContext} from './owner_hf_execution_context.js';
import {validateOwnerHfResult} from './owner_hf_result.js';
import {persistTrainingTerminalResult} from './training_plan_state.js';

// One-way receipt delivery. Only an existing one-shot claim can receive a
// result. No source, authorization, plan or receipt is returned to the caller.
export async function handleOwnerHfReceipt(request,env,now=Math.floor(Date.now()/1000)) {
  if (env.OWNER_HF_RESULT_READ_ENABLED!=='true') return new Response(null,{status:404});
  const reply=accepted=>Response.json({accepted},{status:accepted?200:403,headers:{'cache-control':'no-store'}});
  try {
    if(request.method!=='POST'||request.headers.get('content-type')!=='application/json'||
        typeof env.OWNER_HF_CLAIM_KEY_B64!=='string') return reply(false);
    const body=await readJsonRequest(request,136*1024);
    if(!body || Object.keys(body).sort().join(',')!=='issued_at,receipt_json,signature' ||
        !Number.isSafeInteger(body.issued_at)||Math.abs(now-body.issued_at)>30||
        typeof body.receipt_json!=='string'||new TextEncoder().encode(body.receipt_json).length>65536||
        typeof body.signature!=='string'||!/^[a-f0-9]{64}$/.test(body.signature)) return reply(false);
    const raw=Uint8Array.from(atob(env.OWNER_HF_CLAIM_KEY_B64),c=>c.charCodeAt(0));
    if (raw.length!==32) return reply(false);
    const key=await crypto.subtle.importKey('raw',raw,{name:'HMAC',hash:'SHA-256'},false,['verify']);
    raw.fill(0);
    const message=['gpu-control/hf-eval-receipt/v1',String(body.issued_at),body.receipt_json].join('\n');
    const signature=Uint8Array.from(body.signature.match(/../g),x=>parseInt(x,16));
    if(!await crypto.subtle.verify('HMAC',key,signature,new TextEncoder().encode(message))) return reply(false);
    const receipt=JSON.parse(body.receipt_json);
    const {owner,run_id:run,plan_fingerprint:fp}=receipt;
    const ctx=await loadOwnerHfExecutionContext(env.DB,owner,run,fp);
    const claim=await env.DB.prepare(`SELECT claimed_at FROM owner_hf_execution_claims
      WHERE plan_id=? AND owner_id=? AND fingerprint=? AND space_revision=?`)
      .bind(run,owner,fp,ctx.approved_plan.expected_space_revision).first();
    if (!claim || claim.claimed_at>now || !receipt.tensor_observation) return reply(false);
    const result=await validateOwnerHfResult(ctx,receipt);
    return reply(await persistTrainingTerminalResult(env.DB,owner,run,fp,result,now,
      {allowHfEvaluation:true,expectedPlanJson:ctx.saved_plan_json}));
  } catch {return reply(false);}
}
