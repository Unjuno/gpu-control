import {readJsonRequest} from './http_request_body.js';
import {canonicalJson} from './canonical_json.js';
import {validGatewayPrepare} from './experiment_input_contract.js';
import {HUMAN_AUTHORIZATION_TTL_SECONDS} from './human_authorization_policy.js';
import {WORKLOADS} from './workload_registry.js';
import {sha256Hex} from './sha256.js';
import {matchesOwnerKaggleArtifact} from './registered_prepare.js';

const spec=WORKLOADS.huggingface_evaluation;
const bytes=hex=>Uint8Array.from(hex.match(/../g),pair=>parseInt(pair,16));
const hex=(value,length)=>typeof value==='string' && value.length===length && /^[a-f0-9]+$/.test(value);

// This route can only consume a prior owner dispatch. It never creates a
// plan or returns a credential, handle, artifact, or reason for rejection.
export async function handleOrbituneClaim(request,env,now=Math.floor(Date.now()/1000)) {
  const reply=accepted=>Response.json({accepted},{status:accepted?200:403,headers:{'cache-control':'no-store'}});
  try {
    if(request.method!=='POST'||request.headers.get('content-type')!=='application/json') return reply(false);
    const b=await readJsonRequest(request,2048);
    if(!b||Object.keys(b).sort().join(',')!=='artifact,expires_at,fingerprint,proof,revision,run_id,runtime_seconds'||
       !hex(b.run_id,32)||!hex(b.fingerprint,64)||!hex(b.proof,64)||b.revision!==spec.source_revision||
       !Number.isSafeInteger(b.expires_at)||b.expires_at<=now||b.expires_at>now+HUMAN_AUTHORIZATION_TTL_SECONDS||
       !validGatewayPrepare({idempotency_key:'registered-claim',workload:spec.id,repository:spec.repository,
         commit:spec.source_sha,max_cost_usd:'0',runtime_seconds:b.runtime_seconds,parameters:b.artifact})) return reply(false);
    const row=await env.DB.prepare(`SELECT p.owner_id,p.approved_plan_json,p.source_run_id,a.authorization_id
      FROM gateway_delegated_plans p JOIN gateway_delegated_authorizations a
        ON a.plan_id=p.id AND a.owner_id=p.owner_id AND a.fingerprint=p.fingerprint
      WHERE p.id=? AND p.fingerprint=? AND p.workload=? AND a.expires_at=?`)
      .bind(b.run_id,b.fingerprint,spec.id,b.expires_at).first();
    if(!row||!hex(row.authorization_id,32)) return reply(false);
    const keyBytes=bytes(row.authorization_id);
    const key=await crypto.subtle.importKey('raw',keyBytes,{name:'HMAC',hash:'SHA-256'},false,['verify']);
    keyBytes.fill(0);
    const message=['gpu-control/orbitune-claim/v1',b.run_id,b.fingerprint,b.expires_at,b.revision].join('\n');
    if(!await crypto.subtle.verify('HMAC',key,bytes(b.proof),new TextEncoder().encode(message))) return reply(false);
    const plan=JSON.parse(row.approved_plan_json);
    if(plan.schema_version!==2||plan.workload!==spec.id||plan.provider!==spec.provider||
       plan.repository!==spec.repository||plan.source_sha!==spec.source_sha||plan.runtime_seconds!==b.runtime_seconds||
       plan.cost_classification!=='FREE_QUOTA'||plan.known_cost_usd!=='0'||plan.max_cost_usd!=='0'||
       plan.paid_fallback_allowed!==false||plan.image_digest!==spec.adapter_manifest.image_digest||
       canonicalJson(plan.workload_manifest)!==canonicalJson(spec.adapter_manifest)||
       canonicalJson(plan.parameters)!==canonicalJson(b.artifact)||
       await sha256Hex(row.owner_id)!==plan.owner_binding_sha256||
       await sha256Hex(canonicalJson(plan))!==b.fingerprint ||
       !await matchesOwnerKaggleArtifact(env,row.owner_id,b.artifact,row.source_run_id)) return reply(false);
    const claimed=await env.DB.prepare(`INSERT INTO registered_hf_execution_claims
        (run_id,plan_fingerprint,claimed_at)
      SELECT p.id,p.fingerprint,? FROM gateway_delegated_plans p
      JOIN gateway_delegated_authorizations a ON a.plan_id=p.id AND a.owner_id=p.owner_id AND a.fingerprint=p.fingerprint
      JOIN provider_free_run_authorizations f ON f.run_id=p.id AND f.plan_fingerprint=p.fingerprint
      JOIN provider_free_policies q ON q.provider=f.provider
      WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND p.workload=? AND p.approved_plan_json=?
        AND p.state='submitted' AND p.submit_attempted_at BETWEEN a.consumed_at AND ?
        AND p.cancelled_at IS NULL AND p.terminal_at IS NULL AND p.expires_at>=a.expires_at
        AND a.authorization_id=? AND a.authorization_source='chatgpt_mcp_write_confirmation'
        AND a.authorized_at=a.consumed_at AND a.expires_at=? AND a.expires_at>a.authorized_at
        AND a.expires_at-a.authorized_at<=? AND f.provider=? AND f.authorized_microusd=0
        AND q.max_cost_microusd=0 AND q.paid_fallback_allowed=0
      ON CONFLICT(run_id) DO NOTHING RETURNING run_id`).bind(now,b.run_id,row.owner_id,b.fingerprint,spec.id,
        row.approved_plan_json,now,row.authorization_id,b.expires_at,HUMAN_AUTHORIZATION_TTL_SECONDS,spec.provider).first();
    return reply(claimed?.run_id===b.run_id);
  } catch { return reply(false); }
}
