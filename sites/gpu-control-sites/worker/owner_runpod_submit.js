import {matchesRunpodRelease} from './owner_runpod_plan.js';
import { authorizeTrainingMcpSubmit, getTrainingAuthorization } from './training_authorization.js';
import { assessModalTrainingBudget, readProviderBudgetPolicy } from './provider_budget_policy.js';
import { claimTrainingDispatch, findTrainingLeaseHolder, cpuStageLeaseEvidence } from './training_dispatch_claim.js';
import { ownerTrainingExecutionConfig } from './training_runtime_profile.js';
import { OWNER_TRAINING_MAX_MONTHLY_MICROUSD } from './training_policy.js';
import { previewTrainingPlan } from './training_preview.js';
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';
import { readOwnerRunpodOfferForPlan } from './owner_runpod_offer_reader.js';
import { ownerRunpodPipelineConfigured } from './owner_runpod_admission.js';
import { recordOwnerRunpodSourceRejection } from './owner_runpod_rejection.js';
import { verifyOwnerRunpodEndpointAccess } from './owner_runpod_status_transport.js';

const blocked=(runId,reason,summary)=>({schema_version:2,status:'blocked',human_summary:summary,
  machine_state:{run_id:runId,provider:'runpod_gpu'},next_allowed_actions:['training_status'],blocking_reason:reason});

/** Start only the fixed CPU source stage of the exact owner-confirmed plan.
 * A lost response is reconciled through the same run; never submit a new plan.
 * Release is disabled until the complete downstream pipeline is verified.
 */
export async function submitOwnerRunpodSource(env,owner,runId,fingerprint,plan,savedPlanJson,controlPlaneSha,
    delegate,isConfigured,getSourceToken,{readOffer=readOwnerRunpodOfferForPlan,
      verifyEndpointAccess=verifyOwnerRunpodEndpointAccess,now=Math.floor(Date.now()/1000)}={}) {
  if (plan?.provider_charge_hard_capped!==true)
    return {...blocked(runId,'RUNPOD_COST_BOUND_UNVERIFIED','自動再試行・保存・制御を含む実験単位の請求上限が未確認です。準備もGPU実行も開始していません。'),
      next_allowed_actions:['training_preview']};
  if (!matchesRunpodRelease(env,plan,now))
    return {...blocked(runId,'RUNPOD_FRESH_PLAN_REQUIRED','見積もり専用または料金条件が変わった計画です。再見積もり後に新しい計画を確認してください。'),
      next_allowed_actions:['training_preview']};
  if (!ownerRunpodPipelineConfigured(env) || !isConfigured(env))
    return blocked(runId,'OWNER_RUNPOD_ADMISSION_DISABLED','RunPodの実行経路はまだ有効ではありません。');
  try {
    const schema=await env.DB.prepare(`SELECT COUNT(*) AS n FROM sqlite_master WHERE type='table' AND name IN
      ('owner_runpod_source_stages','owner_runpod_input_descriptions','owner_runpod_upload_stages',
       'owner_runpod_execution_claims','owner_runpod_claim_credentials','owner_runpod_inputs','owner_runpod_submissions')`).first();
    if (schema?.n!==7) return blocked(runId,'OWNER_RUNPOD_SCHEMA_NOT_READY','RunPodの実行記録が未準備のため開始しません。');
    const multipart=await env.DB.prepare(`SELECT COUNT(*) AS n FROM sqlite_master WHERE type='table' AND name IN
      ('owner_runpod_multipart_uploads','owner_runpod_multipart_parts')`).first();
    if (multipart?.n!==2) return blocked(runId,'OWNER_RUNPOD_SCHEMA_NOT_READY','RunPodの分割転送が未準備のため開始しません。');
  } catch {return blocked(runId,'OWNER_RUNPOD_SCHEMA_NOT_READY','RunPodの実行記録を確認できません。');}
  const config=ownerTrainingExecutionConfig(env);
  const cost=plan.estimated_staging_cost_microusd;
  if (plan.provider!=='runpod_gpu' || plan.execution_kind!=='owner_selected_python' ||
      await sha256Hex(JSON.stringify([owner,savedPlanJson]))!==fingerprint ||
      plan.control_plane_sha!==controlPlaneSha || plan.staging_image_id!==env.OWNER_RUNPOD_STAGE_IMAGE_ID ||
      !/^im-[A-Za-z0-9]{8,128}$/.test(plan.staging_image_id||'') ||
      plan.staging_hourly_microusd!==config.staging_hourly_microusd ||
      plan.staging_quote_expires_at!==config.quote_expires_at || !Number.isSafeInteger(cost) || cost<1 ||
      !Number.isSafeInteger(config.monthly_microusd) || config.monthly_microusd<1 ||
      config.monthly_microusd>OWNER_TRAINING_MAX_MONTHLY_MICROUSD ||
      plan.staging_quote_expires_at<=now || plan.quote_expires_at<=now)
    return blocked(runId,'OWNER_RUNPOD_PLAN_INVALID','準備環境または費用条件が現在の計画と一致しません。');
  const assessment=assessModalTrainingBudget(await readProviderBudgetPolicy(env.DB),{maxCostMicrousd:cost,
    monthlyLimitMicrousd:config.monthly_microusd,monthlyMaximumMicrousd:OWNER_TRAINING_MAX_MONTHLY_MICROUSD,
    requireRemaining:true,requireGpuAdmission:false});
  if (!assessment.ready) return blocked(runId,assessment.blocker||'PROVIDER_BUDGET_POLICY_UNAVAILABLE',
    'CPU準備の予算枠を確認できません。');
  let token,preview;
  try {
    token=await getSourceToken(plan.repository);
    if (token!=null && (typeof token!=='string' || !/^[\x21-\x7e]{20,4096}$/.test(token)))
      return blocked(runId,'TRAINING_SOURCE_TOKEN_INVALID','リポジトリの読取認証を確認できません。');
    const overlay=plan.experiment_overlay;
    const inline=overlay ? {experiment_manifest:JSON.parse(overlay.manifest_json),dependency_lock_text:overlay.lock_text} : {};
    preview=await previewTrainingPlan(env,owner,{provider:'runpod_gpu',registration_id:plan.registration_id,
      execution_spec_id:plan.execution_spec_id,runtime_seconds:plan.runtime_seconds,
      max_cost_microusd:plan.max_cost_microusd,...inline},async()=>token,{probeRunpodAccess:false});
    const source=preview?.machine_state;
    if (preview?.blocking_reason!=='OWNER_RUNPOD_ADAPTER_NOT_READY' || !source?.source_readiness?.ready ||
        ['repository','commit','execution_spec_id','manifest_sha256'].some(key=>source[key]!==plan[key]) ||
        source.dependency_lock?.sha256!==plan.lock_sha256 || source.dependency_lock?.path!==plan.dependencies_lock ||
        canonicalJson(source.manifest)!==canonicalJson(plan.manifest) ||
        canonicalJson(plan.command)!==canonicalJson(['python',plan.manifest.entrypoint,...(plan.manifest.arguments||[])]) ||
        canonicalJson(source.experiment_overlay??null)!==canonicalJson(plan.experiment_overlay??null))
      return blocked(runId,'TRAINING_PLAN_EXPIRED','固定commitの実験条件が計画と一致しません。');
    const offer=await readOffer(env,{plan});
    if (offer?.provider_charge_hard_capped!==true || offer.evidence_sha256!==plan.funding.evidence_sha256)
      return blocked(runId,'RUNPOD_COST_BOUND_UNVERIFIED','実行料金の上限を再確認できません。');
  } catch {return blocked(runId,'OWNER_RUNPOD_PREFLIGHT_UNAVAILABLE','リポジトリまたはRunPodの現在の実行条件を確認できません。');}
  try {
    const queue=await verifyEndpointAccess(env,{observeQueue:true});
    if (queue?.state!=='empty') return blocked(runId,'RUNPOD_QUEUE_NOT_EMPTY_OR_UNKNOWN',
      'RunPodの待機・実行中ジョブがゼロと確認できないため、CPU準備を開始していません。');
  }
  catch {return blocked(runId,'RUNPOD_OWNER_ACCESS_UNVERIFIED','RunPodの専用キーまたはエンドポイントへの接続を確認できません。準備は開始していません。');}
  now=Math.floor(Date.now()/1000);
  let auth=await getTrainingAuthorization(env.DB,owner,runId,fingerprint);
  if (!auth || auth.expires_at<=now || auth.consumed_at!==null) {
    if (await authorizeTrainingMcpSubmit(env.DB,owner,runId,fingerprint,controlPlaneSha,now))
      auth=await getTrainingAuthorization(env.DB,owner,runId,fingerprint);
  }
  if (!auth || !['site_owner_plan_confirmation','chatgpt_mcp_write_confirmation'].includes(auth.authorization_source) ||
      auth.authorized_by!==owner || auth.control_plane_sha!==controlPlaneSha ||
      auth.decision_record_id!==`training-plan:${runId}:${fingerprint}` || auth.target_repository!==plan.repository ||
      auth.target_sha!==plan.commit || auth.image_digest!==plan.image_digest || auth.provider!==plan.provider ||
      auth.provider_resource_id!==plan.provider_resource_id || auth.gpu_count!==plan.gpu_count ||
      auth.runtime_seconds!==plan.runtime_seconds || auth.max_cost_microusd!==plan.max_cost_microusd ||
      auth.authorized_at===null || auth.expires_at<=now || auth.consumed_at!==null)
    return blocked(runId,'TRAINING_AUTHORIZATION_REQUIRED','この実験計画の所有者認証を確認できません。');
  const reservation = {isolatedKaggleFingerprint:env.OWNER_ISOLATED_KAGGLE_FINGERPRINT,
    kind:'owner_runpod_stage',source:'owner_selected_training',requestedMicrousd:cost,
    ...await cpuStageLeaseEvidence(env,owner,delegate)};
  const claimed=await claimTrainingDispatch(env.DB,owner,runId,fingerprint,now,config.monthly_microusd,auth,
    OWNER_TRAINING_MAX_MONTHLY_MICROUSD,reservation);
  if (!claimed) {
    const response = blocked(runId,'TRAINING_DISPATCH_NOT_RESERVED','実験または準備費用の枠を確保できません。');
    const previous = await findTrainingLeaseHolder(env.DB, owner, runId, now, reservation).catch(() => null);
    if (!previous || !/^[0-9a-f]{32}$/.test(previous.id)) return response;
    return {...response, machine_state:{run_id:runId,possible_previous_run_id:previous.id},
      next_allowed_actions:['training_list','training_status']};
  }
  const authorization={...auth,owner,run_id:runId,plan_fingerprint:fingerprint};delete authorization.consumed_at;
  let state='uncertain';
  try {
    const result=await delegate(env,owner,'training_submit',{run_id:runId,plan_fingerprint:fingerprint,
      saved_plan_json:savedPlanJson,plan:{...plan,run_id:runId},authorization,authorization_expires_at:auth.expires_at,
      staging_budget_reservation:{run_id:runId,plan_fingerprint:fingerprint,source:'owner_selected_training',reserved_microusd:cost},
      ...(token ? {source_token:token} : {})});
    if (result?.state==='preparing') state='staging';
    if (result?.state==='blocked' && result.reason==='OWNER_RUNPOD_SOURCE_ADMISSION_DISABLED' &&
        await recordOwnerRunpodSourceRejection(env.DB,owner,runId,fingerprint,result.reason))
      return blocked(runId,result.reason,'RunPodの準備環境が無効のため開始せず、準備費用の予約を解放しました。');
  } catch { /* An ambiguous request may have created the stage. */ }
  return {schema_version:2,status:'pending',human_summary:'RunPodのソース準備を確認します。',
    machine_state:{run_id:runId,provider:'runpod_gpu',state},next_allowed_actions:['training_status'],blocking_reason:null};
}
