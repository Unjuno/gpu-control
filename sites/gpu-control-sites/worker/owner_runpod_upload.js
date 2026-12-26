import {runpodInputLimits,RUNPOD_SOURCE_BYTES} from './owner_runpod_input_limits.js';
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';
import { getTrainingAuthorization } from './training_authorization.js';
import { reserveOwnerKaggleStatus } from './owner_kaggle_receipt.js';
import { prepareOwnerRunpodWorkerEnvelope } from './owner_runpod_worker_envelope.js';
import { OWNER_RUNPOD_PREPARATION_SECONDS } from './owner_runpod_plan.js';

const hash=x=>typeof x==='string' && /^[a-f0-9]{64}$/.test(x);
const exact=(v,keys)=>v && typeof v==='object' && !Array.isArray(v) &&
  Object.keys(v).sort().join(',')===[...keys].sort().join(',');

/** Transfer the already-described immutable inputs once. Never submit a GPU job. */
export async function progressOwnerRunpodUpload(env,{owner,runId,planFingerprint,delegate,now}) {
  if (!env?.DB || typeof owner!=='string' || !owner || owner.length>256 || !/^[a-f0-9]{32}$/.test(runId||'') ||
      !hash(planFingerprint) || typeof delegate!=='function' || !Number.isSafeInteger(now) || now<0)
    throw new Error('OWNER_RUNPOD_UPLOAD_INVALID');
  const row=await env.DB.prepare(`SELECT p.plan_json,p.expires_at,p.dispatch_claimed_at,p.cancel_requested_at,
      p.dispatch_rejection,p.cleanup_confirmed_at,d.stage_binding_json,d.metadata_json,d.state AS description_state
    FROM training_plans p JOIN owner_runpod_input_descriptions d
      ON d.plan_id=p.id AND d.owner_id=p.owner_id AND d.fingerprint=p.fingerprint
    WHERE p.owner_id=? AND p.id=? AND p.fingerprint=?`).bind(owner,runId,planFingerprint).first();
  if (!row || row.dispatch_claimed_at==null || row.cancel_requested_at!=null || row.dispatch_rejection!=null ||
      row.cleanup_confirmed_at!=null || row.description_state!=='described' || typeof row.plan_json!=='string' ||
      new TextEncoder().encode(row.plan_json).length>65536 || await sha256Hex(JSON.stringify([owner,row.plan_json]))!==planFingerprint)
    throw new Error('OWNER_RUNPOD_UPLOAD_INVALID');
  let plan,binding,metadata;
  try {plan=JSON.parse(row.plan_json);binding=JSON.parse(row.stage_binding_json);metadata=JSON.parse(row.metadata_json);}
  catch {throw new Error('OWNER_RUNPOD_UPLOAD_INVALID');}
  if (plan?.provider!=='runpod_gpu' || plan.execution_kind!=='owner_selected_python' ||
      binding?.commit!==plan.commit || binding.manifest_sha256!==plan.manifest_sha256 || binding.lock_sha256!==plan.lock_sha256 ||
      !exact(metadata,['repository','commit','manifest_sha256','lock_sha256','wheelhouse_digest','source','wheelhouse']) ||
      metadata.repository!==plan.repository || metadata.commit!==plan.commit || metadata.manifest_sha256!==plan.manifest_sha256 ||
      metadata.lock_sha256!==plan.lock_sha256 || metadata.wheelhouse_digest!==binding.wheelhouse_sha256)
    throw new Error('OWNER_RUNPOD_UPLOAD_INVALID');
  for (const [kind,limit] of [['source',RUNPOD_SOURCE_BYTES],['wheelhouse',runpodInputLimits(plan).archive]])
    if (!exact(metadata[kind],['sha256','size_bytes']) || !hash(metadata[kind].sha256) ||
        !Number.isSafeInteger(metadata[kind].size_bytes) || metadata[kind].size_bytes<1 || metadata[kind].size_bytes>limit)
      throw new Error('OWNER_RUNPOD_UPLOAD_INVALID');
  let stage=await env.DB.prepare(`SELECT state,worker_plan_json,worker_fingerprint FROM owner_runpod_upload_stages
    WHERE plan_id=? AND owner_id=? AND fingerprint=?`).bind(runId,owner,planFingerprint).first();
  if (stage?.state==='uploaded') return {state:'uploaded'};
  if (!stage) {
    const auth=await getTrainingAuthorization(env.DB,owner,runId,planFingerprint);
    if (!auth || !Number.isSafeInteger(row.dispatch_claimed_at) || !Number.isSafeInteger(row.expires_at) ||
        auth.authorized_by!==owner || auth.consumed_at!==row.dispatch_claimed_at ||
        !Number.isSafeInteger(auth.expires_at) || auth.expires_at<=row.dispatch_claimed_at ||
        row.expires_at<=row.dispatch_claimed_at || now<row.dispatch_claimed_at ||
        now>=row.dispatch_claimed_at+OWNER_RUNPOD_PREPARATION_SECONDS ||
        !Number.isSafeInteger(plan.staging_quote_expires_at) || plan.staging_quote_expires_at<=now) return {state:'uncertain'};
    const claim=await env.DB.prepare(`INSERT INTO owner_runpod_upload_stages(plan_id,owner_id,fingerprint,state,claimed_at)
      SELECT p.id,p.owner_id,p.fingerprint,'binding',? FROM training_plans p
      JOIN owner_runpod_input_descriptions d ON d.plan_id=p.id AND d.owner_id=p.owner_id AND d.fingerprint=p.fingerprint
      JOIN training_authorizations a ON a.plan_id=p.id AND a.owner_id=p.owner_id AND a.fingerprint=p.fingerprint
      JOIN modal_compute_budget_reservations r ON r.run_id=p.id AND r.plan_fingerprint=p.fingerprint
      WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND p.dispatch_claimed_at IS NOT NULL
        AND p.expires_at>p.dispatch_claimed_at AND p.dispatch_claimed_at<=? AND p.dispatch_claimed_at+1800>?
        AND p.cancel_requested_at IS NULL AND p.dispatch_rejection IS NULL AND p.cleanup_confirmed_at IS NULL
        AND d.state='described' AND d.metadata_json=? AND d.stage_binding_json=?
        AND a.authorized_by=p.owner_id AND a.consumed_at=p.dispatch_claimed_at AND a.expires_at>p.dispatch_claimed_at
        AND json_extract(p.plan_json,'$.staging_quote_expires_at')>?
        AND r.source='owner_selected_training' AND r.reserved_microusd=json_extract(p.plan_json,'$.estimated_staging_cost_microusd')
      ON CONFLICT(plan_id) DO NOTHING RETURNING plan_id`)
      .bind(now,runId,owner,planFingerprint,now,now,canonicalJson(metadata),canonicalJson(binding),now).first();
    if (!claim) return {state:'uncertain'};
    try {
      const envelope=await prepareOwnerRunpodWorkerEnvelope(env,{owner,runId,planFingerprint,staged:metadata,now,externalStaging:true});
      const saved=await env.DB.prepare(`UPDATE owner_runpod_upload_stages SET state='bound',worker_plan_json=?,worker_fingerprint=?
        WHERE plan_id=? AND owner_id=? AND fingerprint=? AND state='binding' AND EXISTS (SELECT 1 FROM training_plans p
          WHERE p.id=owner_runpod_upload_stages.plan_id AND p.owner_id=owner_runpod_upload_stages.owner_id
            AND p.fingerprint=owner_runpod_upload_stages.fingerprint AND p.cancel_requested_at IS NULL
            AND p.dispatch_rejection IS NULL AND p.cleanup_confirmed_at IS NULL) RETURNING plan_id`)
        .bind(canonicalJson(envelope.plan),envelope.plan_fingerprint,runId,owner,planFingerprint).first();
      if (!saved) return {state:'uncertain'};
      const authorization={...auth,owner,run_id:runId,plan_fingerprint:planFingerprint};delete authorization.consumed_at;
      const result=await delegate(env,owner,'training_submit',{run_id:runId,plan_fingerprint:planFingerprint,
        saved_plan_json:row.plan_json,plan:{...plan,run_id:runId},authorization,authorization_expires_at:auth.expires_at,
        authorization_dispatch_at:row.dispatch_claimed_at,
        staging_budget_reservation:{run_id:runId,plan_fingerprint:planFingerprint,source:'owner_selected_training',
          reserved_microusd:plan.estimated_staging_cost_microusd},
        runpod_upload_ticket:{stage_binding:binding,worker_plan:envelope.plan,worker_fingerprint:envelope.plan_fingerprint},
        runpod_stage_key_b64:envelope.callback_key_b64});
      return {state:result?.state==='preparing'?'uploading':'uncertain'};
    } catch {return {state:'uncertain'};}
  }
  if (stage.state!=='bound' || typeof stage.worker_plan_json!=='string' || !hash(stage.worker_fingerprint)) return {state:'uncertain'};
  let worker;
  try {worker=JSON.parse(stage.worker_plan_json);} catch {throw new Error('OWNER_RUNPOD_UPLOAD_INVALID');}
  if (await sha256Hex(canonicalJson(worker))!==stage.worker_fingerprint || worker.run_id!==runId ||
      worker.owner_binding_sha256!==await sha256Hex(owner) || worker.source_sha256!==metadata.source.sha256 ||
      worker.wheelhouse_sha256!==metadata.wheelhouse_digest) throw new Error('OWNER_RUNPOD_UPLOAD_INVALID');
  await reserveOwnerKaggleStatus(env.DB,now);
  let result;
  try {result=await delegate(env,owner,'training_status',{run_id:runId,plan_fingerprint:planFingerprint,
    saved_plan_json:row.plan_json,approved_plan:{...plan,run_id:runId},
    runpod_upload_ticket:{stage_binding:binding,worker_plan:worker,worker_fingerprint:stage.worker_fingerprint}});}
  catch {return {state:'uncertain'};}
  if (exact(result,['state']) && result.state==='preparing') return {state:'uploading'};
  if (result?.state==='uncertain') return {state:'uncertain'};
  const m=result?.input_metadata,s=result?.stage_stop;
  if (!exact(result,['state','phase','input_metadata','stage_stop']) || result.state!=='staging' || result.phase!=='inputs_uploaded' ||
      !exact(m,['commit','source_sha256','wheelhouse_sha256']) || m.commit!==plan.commit ||
      m.source_sha256!==metadata.source.sha256 || m.wheelhouse_sha256!==metadata.wheelhouse.sha256 ||
      !exact(s,['sandbox_id','commit','exit_code']) || !/^sb-[A-Za-z0-9]{8,128}$/.test(s.sandbox_id||'') ||
      s.commit!==plan.commit || s.exit_code!==0) throw new Error('OWNER_RUNPOD_UPLOAD_INVALID');
  const updated=await env.DB.prepare(`UPDATE owner_runpod_upload_stages SET state='uploaded',sandbox_id=?,uploaded_at=?
    WHERE plan_id=? AND owner_id=? AND fingerprint=? AND state='bound' AND worker_fingerprint=?
      AND EXISTS (SELECT 1 FROM training_plans p WHERE p.id=owner_runpod_upload_stages.plan_id AND p.owner_id=owner_runpod_upload_stages.owner_id
        AND p.fingerprint=owner_runpod_upload_stages.fingerprint AND p.cancel_requested_at IS NULL
        AND p.dispatch_rejection IS NULL AND p.cleanup_confirmed_at IS NULL)
      AND (SELECT COUNT(*) FROM ${runpodInputLimits(plan).inputs} i WHERE i.plan_id=owner_runpod_upload_stages.plan_id
        AND i.owner_id=owner_runpod_upload_stages.owner_id AND i.plan_fingerprint=owner_runpod_upload_stages.fingerprint
        AND i.worker_fingerprint=owner_runpod_upload_stages.worker_fingerprint AND i.state='ready'
        AND ((i.kind='source' AND i.sha256=? AND i.size_bytes=?) OR (i.kind='wheelhouse' AND i.sha256=? AND i.size_bytes=?)))=2
    RETURNING plan_id`).bind(s.sandbox_id,now,runId,owner,planFingerprint,stage.worker_fingerprint,
      metadata.source.sha256,metadata.source.size_bytes,metadata.wheelhouse.sha256,metadata.wheelhouse.size_bytes).first();
  return {state:updated?'uploaded':'uncertain'};
}
