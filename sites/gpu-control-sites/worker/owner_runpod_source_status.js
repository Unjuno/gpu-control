import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';
import { reserveOwnerKaggleStatus } from './owner_kaggle_receipt.js';
import { recordOwnerRunpodSourceRejection } from './owner_runpod_rejection.js';

const h64=x=>typeof x==='string' && /^[a-f0-9]{64}$/.test(x);
const exact=(value,keys)=>value && typeof value==='object' && !Array.isArray(value) &&
  Object.keys(value).sort().join(',')===[...keys].sort().join(',');

/** Observe only the fixed CPU stage for an already claimed owner plan.
 * Never launches a stage or GPU. Persist a stopped-stage receipt separately
 * from output and cleanup; the source and checkpoint Volumes still exist.
 */
export async function observeOwnerRunpodSource(env,{owner,runId,planFingerprint,delegate,now}) {
  if (!env?.DB || typeof owner!=='string' || !owner || owner.length>256 || !/^[a-f0-9]{32}$/.test(runId||'') ||
      !h64(planFingerprint) || typeof delegate!=='function' || !Number.isSafeInteger(now) || now<0)
    throw new Error('OWNER_RUNPOD_SOURCE_STATUS_INVALID');
  const row=await env.DB.prepare(`SELECT plan_json,dispatch_claimed_at,dispatch_rejection,cancel_requested_at,cleanup_confirmed_at
    FROM training_plans WHERE owner_id=? AND id=? AND fingerprint=?`).bind(owner,runId,planFingerprint).first();
  if (!row || row.dispatch_claimed_at==null || row.dispatch_rejection!=null || row.cleanup_confirmed_at!=null ||
      typeof row.plan_json!=='string' || new TextEncoder().encode(row.plan_json).length>65536 ||
      await sha256Hex(JSON.stringify([owner,row.plan_json]))!==planFingerprint) throw new Error('OWNER_RUNPOD_SOURCE_STATUS_INVALID');
  const plan=JSON.parse(row.plan_json);
  if (plan?.provider!=='runpod_gpu' || plan.execution_kind!=='owner_selected_python' ||
      !/^[a-f0-9]{40}$/.test(plan.commit||'')) throw new Error('OWNER_RUNPOD_SOURCE_STATUS_INVALID');
  const saved=await env.DB.prepare(`SELECT source_commit,binding_json FROM owner_runpod_source_stages
    WHERE plan_id=? AND owner_id=? AND fingerprint=?`).bind(runId,owner,planFingerprint).first();
  if (saved) {
    if (saved.source_commit!==plan.commit) throw new Error('OWNER_RUNPOD_SOURCE_STATUS_INVALID');
    return {state:'source_ready'};
  }
  await reserveOwnerKaggleStatus(env.DB,now);
  const result=await delegate(env,owner,'training_status',{run_id:runId,plan_fingerprint:planFingerprint,
    saved_plan_json:row.plan_json,approved_plan:{...plan,run_id:runId}});
  if (exact(result,['state']) && result.state==='preparing') return {state:'staging'};
  if (exact(result,['state','reason']) && result.state==='blocked' &&
      result.reason==='OWNER_RUNPOD_SOURCE_ADMISSION_DISABLED') {
    if (await recordOwnerRunpodSourceRejection(env.DB,owner,runId,planFingerprint,result.reason))
      return {state:'blocked',reason:result.reason};
    return {state:'uncertain'};
  }
  if (result?.state==='uncertain') return {state:'uncertain'};
  if (!exact(result,['state','phase','stage_binding','stage_stop']) || result.state!=='staging' || result.phase!=='source_ready')
    throw new Error('OWNER_RUNPOD_SOURCE_STATUS_INVALID');
  const b=result.stage_binding,s=result.stage_stop;
  if (!exact(s,['sandbox_id','commit','exit_code']) || !/^sb-[A-Za-z0-9]{8,128}$/.test(s.sandbox_id||'') ||
      s.commit!==plan.commit || s.exit_code!==0 ||
      !exact(b,['commit','manifest_sha256','lock_sha256','dependencies_lock','entrypoint','wheelhouse_sha256',
        'wheelhouse_packages','wheelhouse_bytes']) || b.commit!==plan.commit || b.manifest_sha256!==plan.manifest_sha256 ||
      b.lock_sha256!==plan.lock_sha256 || b.dependencies_lock!==plan.dependencies_lock || b.entrypoint!==plan.command?.[1] ||
      !h64(b.wheelhouse_sha256) || !Number.isSafeInteger(b.wheelhouse_packages) || b.wheelhouse_packages<1 ||
      b.wheelhouse_packages>128 || !Number.isSafeInteger(b.wheelhouse_bytes) || b.wheelhouse_bytes<1 ||
      b.wheelhouse_bytes>2*1024**3) throw new Error('OWNER_RUNPOD_SOURCE_STATUS_INVALID');
  const binding=canonicalJson(b);
  const inserted=await env.DB.prepare(`INSERT INTO owner_runpod_source_stages
    (plan_id,owner_id,fingerprint,source_commit,sandbox_id,binding_json,observed_at)
    SELECT p.id,p.owner_id,p.fingerprint,?,?,?,? FROM training_plans p
    WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND p.dispatch_claimed_at IS NOT NULL
      AND p.dispatch_rejection IS NULL AND p.cleanup_confirmed_at IS NULL AND p.cancel_requested_at IS NULL
      AND json_valid(p.plan_json) AND json_extract(p.plan_json,'$.provider')='runpod_gpu'
      AND json_extract(p.plan_json,'$.commit')=?
    ON CONFLICT(plan_id) DO NOTHING RETURNING plan_id`)
    .bind(plan.commit,s.sandbox_id,binding,now,runId,owner,planFingerprint,plan.commit).first();
  if (!inserted) {
    const existing=await env.DB.prepare(`SELECT source_commit,sandbox_id,binding_json FROM owner_runpod_source_stages
      WHERE plan_id=? AND owner_id=? AND fingerprint=?`).bind(runId,owner,planFingerprint).first();
    if (!existing || existing.source_commit!==plan.commit || existing.sandbox_id!==s.sandbox_id || existing.binding_json!==binding)
      return {state:'uncertain'};
  }
  return {state:'source_ready'};
}
