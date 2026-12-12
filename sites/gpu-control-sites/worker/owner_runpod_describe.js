import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';
import { getTrainingAuthorization } from './training_authorization.js';
import { reserveOwnerKaggleStatus } from './owner_kaggle_receipt.js';
import { OWNER_RUNPOD_PREPARATION_SECONDS } from './owner_runpod_plan.js';

const hash=x=>typeof x==='string' && /^[a-f0-9]{64}$/.test(x);
const exact=(v,keys)=>v && typeof v==='object' && !Array.isArray(v) &&
  Object.keys(v).sort().join(',')===[...keys].sort().join(',');

/** Advance or recover the one-shot trusted CPU description, never a GPU job. */
export async function progressOwnerRunpodDescription(env,{owner,runId,planFingerprint,delegate,now}) {
  if (!env?.DB || typeof owner!=='string' || !owner || owner.length>256 || !/^[a-f0-9]{32}$/.test(runId||'') ||
      !hash(planFingerprint) || typeof delegate!=='function' || !Number.isSafeInteger(now) || now<0)
    throw new Error('OWNER_RUNPOD_DESCRIBE_INVALID');
  const row=await env.DB.prepare(`SELECT p.plan_json,p.expires_at,p.dispatch_claimed_at,p.cancel_requested_at,
      p.dispatch_rejection,p.cleanup_confirmed_at,s.source_commit,s.sandbox_id,s.binding_json
    FROM training_plans p JOIN owner_runpod_source_stages s ON s.plan_id=p.id AND s.owner_id=p.owner_id AND s.fingerprint=p.fingerprint
    WHERE p.owner_id=? AND p.id=? AND p.fingerprint=?`).bind(owner,runId,planFingerprint).first();
  if (!row || row.dispatch_claimed_at==null || row.cancel_requested_at!=null || row.dispatch_rejection!=null ||
      row.cleanup_confirmed_at!=null || typeof row.plan_json!=='string' || new TextEncoder().encode(row.plan_json).length>65536 ||
      await sha256Hex(JSON.stringify([owner,row.plan_json]))!==planFingerprint ||
      !/^sb-[A-Za-z0-9]{8,128}$/.test(row.sandbox_id||'')) throw new Error('OWNER_RUNPOD_DESCRIBE_INVALID');
  let plan,binding;
  try {plan=JSON.parse(row.plan_json);binding=JSON.parse(row.binding_json);} catch {throw new Error('OWNER_RUNPOD_DESCRIBE_INVALID');}
  if (plan?.provider!=='runpod_gpu' || plan.execution_kind!=='owner_selected_python' || row.source_commit!==plan.commit ||
      !exact(binding,['commit','manifest_sha256','lock_sha256','dependencies_lock','entrypoint','wheelhouse_sha256','wheelhouse_packages','wheelhouse_bytes']) ||
      binding.commit!==plan.commit || binding.manifest_sha256!==plan.manifest_sha256 || binding.lock_sha256!==plan.lock_sha256 ||
      binding.dependencies_lock!==plan.dependencies_lock || binding.entrypoint!==plan.command?.[1] || !hash(binding.wheelhouse_sha256) ||
      !Number.isSafeInteger(binding.wheelhouse_packages) || binding.wheelhouse_packages<1 || binding.wheelhouse_packages>128 ||
      !Number.isSafeInteger(binding.wheelhouse_bytes) || binding.wheelhouse_bytes<1 || binding.wheelhouse_bytes>2*1024**3)
    throw new Error('OWNER_RUNPOD_DESCRIBE_INVALID');
  const ticket={stage_binding:binding,source_sandbox_id:row.sandbox_id};
  const existing=await env.DB.prepare(`SELECT state,source_sandbox_id,stage_binding_json,metadata_json
    FROM owner_runpod_input_descriptions WHERE plan_id=? AND owner_id=? AND fingerprint=?`)
    .bind(runId,owner,planFingerprint).first();
  if (existing && (existing.source_sandbox_id!==row.sandbox_id || existing.stage_binding_json!==canonicalJson(binding)))
    throw new Error('OWNER_RUNPOD_DESCRIBE_INVALID');
  if (existing?.state==='described') return {state:'described'};
  const args={run_id:runId,plan_fingerprint:planFingerprint,saved_plan_json:row.plan_json,
    runpod_describe_ticket:ticket};
  if (!existing) {
    const auth=await getTrainingAuthorization(env.DB,owner,runId,planFingerprint);
    if (!auth || !Number.isSafeInteger(row.dispatch_claimed_at) || !Number.isSafeInteger(row.expires_at) ||
        auth.authorized_by!==owner || auth.consumed_at!==row.dispatch_claimed_at ||
        !Number.isSafeInteger(auth.expires_at) || auth.expires_at<=row.dispatch_claimed_at ||
        row.expires_at<=row.dispatch_claimed_at || now<row.dispatch_claimed_at ||
        now>=row.dispatch_claimed_at+OWNER_RUNPOD_PREPARATION_SECONDS ||
        !Number.isSafeInteger(plan.staging_quote_expires_at) || plan.staging_quote_expires_at<=now)
      return {state:'uncertain'};
    const claimed=await env.DB.prepare(`INSERT INTO owner_runpod_input_descriptions
      (plan_id,owner_id,fingerprint,source_sandbox_id,stage_binding_json,state,claimed_at)
      SELECT p.id,p.owner_id,p.fingerprint,s.sandbox_id,s.binding_json,'claimed',? FROM training_plans p
      JOIN owner_runpod_source_stages s ON s.plan_id=p.id AND s.owner_id=p.owner_id AND s.fingerprint=p.fingerprint
      JOIN training_authorizations a ON a.plan_id=p.id AND a.owner_id=p.owner_id AND a.fingerprint=p.fingerprint
      JOIN modal_compute_budget_reservations r ON r.run_id=p.id AND r.plan_fingerprint=p.fingerprint
      WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND p.dispatch_claimed_at IS NOT NULL
        AND p.expires_at>p.dispatch_claimed_at AND p.dispatch_claimed_at<=? AND p.dispatch_claimed_at+1800>?
        AND p.cancel_requested_at IS NULL AND p.dispatch_rejection IS NULL AND p.cleanup_confirmed_at IS NULL
        AND a.authorized_by=p.owner_id AND a.consumed_at=p.dispatch_claimed_at AND a.expires_at>p.dispatch_claimed_at
        AND json_extract(p.plan_json,'$.staging_quote_expires_at')>?
        AND s.sandbox_id=? AND s.binding_json=? AND r.source='owner_selected_training'
        AND r.reserved_microusd=json_extract(p.plan_json,'$.estimated_staging_cost_microusd')
      ON CONFLICT(plan_id) DO NOTHING RETURNING plan_id`)
      .bind(now,runId,owner,planFingerprint,now,now,now,row.sandbox_id,canonicalJson(binding)).first();
    if (!claimed) return {state:'uncertain'};
    const authorization={...auth,owner,run_id:runId,plan_fingerprint:planFingerprint};delete authorization.consumed_at;
    try {
      const response=await delegate(env,owner,'training_submit',{...args,plan:{...plan,run_id:runId},authorization,
        authorization_expires_at:auth.expires_at,authorization_dispatch_at:row.dispatch_claimed_at,
        staging_budget_reservation:{run_id:runId,plan_fingerprint:planFingerprint,
          source:'owner_selected_training',reserved_microusd:plan.estimated_staging_cost_microusd}});
      return {state:response?.state==='preparing'?'describing':'uncertain'};
    } catch {return {state:'uncertain'};}
  }
  await reserveOwnerKaggleStatus(env.DB,now);
  let result;
  try {result=await delegate(env,owner,'training_status',{...args,approved_plan:{...plan,run_id:runId}});}
  catch {return {state:'uncertain'};}
  if (exact(result,['state']) && result.state==='preparing') return {state:'describing'};
  if (result?.state==='uncertain') return {state:'uncertain'};
  if (!exact(result,['state','phase','input_metadata','stage_stop']) || result.state!=='staging' || result.phase!=='inputs_described')
    throw new Error('OWNER_RUNPOD_DESCRIBE_INVALID');
  const m=result.input_metadata,s=result.stage_stop;
  if (!exact(s,['sandbox_id','commit','exit_code']) || !/^sb-[A-Za-z0-9]{8,128}$/.test(s.sandbox_id||'') ||
      s.commit!==plan.commit || s.exit_code!==0 ||
      !exact(m,['repository','commit','manifest_sha256','lock_sha256','wheelhouse_digest','source','wheelhouse']) ||
      m.repository!==plan.repository || m.commit!==plan.commit || m.manifest_sha256!==plan.manifest_sha256 ||
      m.lock_sha256!==plan.lock_sha256 || m.wheelhouse_digest!==binding.wheelhouse_sha256)
    throw new Error('OWNER_RUNPOD_DESCRIBE_INVALID');
  for (const [kind,limit] of [['source',68*1024*1024],['wheelhouse',2*1024**3+1024*1024]]) {
    if (!exact(m[kind],['sha256','size_bytes']) || !hash(m[kind].sha256) || !Number.isSafeInteger(m[kind].size_bytes) ||
        m[kind].size_bytes<1 || m[kind].size_bytes>limit) throw new Error('OWNER_RUNPOD_DESCRIBE_INVALID');
  }
  const updated=await env.DB.prepare(`UPDATE owner_runpod_input_descriptions SET state='described',metadata_json=?,sandbox_id=?,described_at=?
    WHERE plan_id=? AND owner_id=? AND fingerprint=? AND state='claimed' AND source_sandbox_id=? AND stage_binding_json=?
      AND EXISTS (SELECT 1 FROM training_plans p WHERE p.id=owner_runpod_input_descriptions.plan_id
        AND p.owner_id=owner_runpod_input_descriptions.owner_id AND p.fingerprint=owner_runpod_input_descriptions.fingerprint
        AND p.cancel_requested_at IS NULL AND p.dispatch_rejection IS NULL AND p.cleanup_confirmed_at IS NULL)
    RETURNING plan_id`).bind(canonicalJson(m),s.sandbox_id,now,runId,owner,planFingerprint,row.sandbox_id,canonicalJson(binding)).first();
  return {state:updated?'described':'uncertain'};
}
