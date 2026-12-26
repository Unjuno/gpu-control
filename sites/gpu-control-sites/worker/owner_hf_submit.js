// Regenerate with python3 workloads/hf-owner/runtime_identity.py.
export const HF_EVALUATOR_DIGEST = 'hf-python-sha256:e8aed75cdc4d5931dd4619b4e1ad60b0598fcf0b3c30b56bb5f6b00a8afea826';
import {authorizeTrainingMcpSubmit,getTrainingAuthorization} from './training_authorization.js';
import {claimTrainingDispatch,cpuStageLeaseEvidence,findTrainingLeaseHolder} from './training_dispatch_claim.js';
import {loadOwnerHfExecutionContext,recordUnsentHfEvaluation} from './owner_hf_execution_context.js';
import {sha256Hex} from './sha256.js';
import {confirmHfCleanup} from './owner_hf_cleanup.js';
import {hfControlCovered,hfControlMatches} from './owner_hf_funding.js';
import {parseHfObservation} from './owner_hf_submit_preflight.js';

export function hfReceiverConfigured(env) {
  try {
    return env.OWNER_HF_RELEASE_ENABLED==='true' && env.OWNER_HF_RESULT_READ_ENABLED==='true' &&
      env.OWNER_HF_CLAIM_ENABLED==='true' && env.OWNER_HF_QUOTA_PREFLIGHT_ENABLED==='true' &&
      typeof env.OWNER_HF_CLAIM_KEY_B64==='string' && atob(env.OWNER_HF_CLAIM_KEY_B64).length===32 &&
      typeof env.OWNER_HF_EXPECTED_SPACE_REVISION==='string' &&
      /^[a-f0-9]{40}$/.test(env.OWNER_HF_EXPECTED_SPACE_REVISION) &&
      (env.OWNER_HF_ADAPTER_COMMIT===undefined || typeof env.OWNER_HF_ADAPTER_COMMIT==='string' &&
        /^[a-f0-9]{40}$/.test(env.OWNER_HF_ADAPTER_COMMIT));
  } catch {return false;}
}

export function hfPreflightConfigured(env, plan, digest) {
  try {
    return hfReceiverConfigured(env) && hfControlMatches(env,plan) && !plan.checkpoint_source &&
      plan.expected_space_revision===env.OWNER_HF_EXPECTED_SPACE_REVISION && plan.image_digest===digest &&
      plan.provider==='huggingface_space' && plan.execution_kind==='owner_selected_python' &&
      plan.provider_resource_id==='gpu-control-provider-adapter/owner_hf_evaluation' &&
      plan.accelerator==='ZeroGPU' && plan.gpu_count===1 && plan.manifest?.task==='evaluate' &&
      plan.max_cost_microusd===0 && plan.provider_max_cost_microusd===0 && plan.paid_fallback_allowed===false &&
      Number.isSafeInteger(plan.runtime_seconds) && plan.runtime_seconds>=1 && plan.runtime_seconds<=60;
  } catch { return false; }
}

// Only the authenticated adapter can supply current, exact-run release evidence.
// The plan, a quota observation, and a release switch alone cannot start work.
export async function submitOwnerHf(env,owner,run,fp,json,control,observation,delegate,getSourceToken,readSavedState) {
  const plan=JSON.parse(json);
  const stop=(reason,summary)=>({schema_version:2,status:'blocked',blocking_reason:reason,
    human_summary:summary,machine_state:{run_id:run,provider:plan.provider,execution_available:false},
    next_allowed_actions:['training_status']});
  if (control!==plan.control_plane_sha || await sha256Hex(JSON.stringify([owner,json]))!==fp)
    return stop('HF_PREFLIGHT_UNAVAILABLE','保存済みの計画と現在の実行環境が一致しません。');
  function checkObservation(value) {
    if (value?.space_access==='verified' && value.space_revision!==plan.expected_space_revision)
      return stop('HF_SPACE_REVISION_CHANGED','評価先Spaceが更新されたため、GPUは起動していません。');
    if (value?.quota_state==='insufficient' || value?.quota_state==='unsafe')
      return stop('HF_FREE_QUOTA_UNAVAILABLE','無料枠が不足しているか、超過利用が記録されています。有償実行には切り替えていません。');
    if (value?.space_access!=='verified' || value.space_stage!=='RUNNING' || value.zero_gpu_configured!==true ||
        value.configured_account_match!==true || value.quota_state!=='sufficient')
      return stop('HF_PREFLIGHT_UNAVAILABLE','同じ非公開Spaceの稼働と無料利用枠を確認できません。');
    if (value.receipt_channel!==(plan.control_reservation_microusd===undefined?'verified_empty_lookup':'receiver_verified'))
      return stop('HF_RECEIPT_CHANNEL_UNAVAILABLE','評価結果の照会経路を確認できないため、GPUを起動していません。');
    return null;
  }
  if (plan.control_reservation_microusd===undefined) {
    const blocked=checkObservation(observation);
    if (blocked) return blocked;
  }
  const reservation={source:'owner_selected_training',kind:'owner_hf_evaluation',
    controlReservationMicrousd:plan.control_reservation_microusd,isolatedKaggleFingerprint:env.OWNER_ISOLATED_KAGGLE_FINGERPRINT,
    ...await cpuStageLeaseEvidence(env,owner,delegate)};
  if (await findTrainingLeaseHolder(env.DB,owner,run,Math.floor(Date.now()/1000),reservation))
    return stop('TRAINING_DISPATCH_NOT_RESERVED','前の実験の停止を確認できません。新しい評価は開始していません。');
  let evidence,token;
  try {
    const reply=await delegate(env,owner,'experiment_capabilities',{owner_hf_release:{
      run_id:run,plan_fingerprint:fp,saved_plan_json:json}});
    evidence=reply?.machine_state?.owner_hf_release;
    if (!evidence && reply?.status==='blocked' && reply?.blocking_reason==='HF_RELEASE_UNVERIFIED' &&
        plan.control_reservation_microusd!==undefined && reply?.machine_state?.owner_hf_readiness) {
      const blocked=checkObservation(parseHfObservation(reply,plan.expected_space_revision));
      if (blocked) return blocked;
    }
    if (reply?.status!=='ok' || evidence?.run_id!==run || evidence.plan_fingerprint!==fp ||
        evidence.space_revision!==plan.expected_space_revision || evidence.image_digest!==plan.image_digest ||
        evidence.control_plane_sha!==control || evidence.provider_cost_cap_microusd!==0 ||
        !hfControlMatches(env,plan) || !hfControlCovered(plan,evidence,run,fp,Math.floor(Date.now()/1000)) ||
        evidence.prepaid_extension_disabled!==true ||
        evidence.isolation_verified!==true || evidence.recovery_verified!==true ||
        evidence.cleanup_supported!==true || evidence.source_transport_verified!==true)
      return stop('HF_RELEASE_UNVERIFIED','非公開Spaceの確認記録、または準備・通信を含む無料枠の有効な裏付けがありません。GPUは起動していません。運用側の確認が必要です。この計画は再送しないでください。');
    if (plan.control_reservation_microusd!==undefined) {
      const blocked=checkObservation(parseHfObservation(reply,plan.expected_space_revision));
      if (blocked) return blocked;
    }
    token=await getSourceToken(plan.repository);
  } catch { return stop('HF_RELEASE_UNAVAILABLE','評価環境または固定ソースを確認できません。'); }
  const now=Math.floor(Date.now()/1000);
  if (!Number.isSafeInteger(evidence.observed_at) || evidence.observed_at>now || now-evidence.observed_at>30)
    return stop('HF_RELEASE_EXPIRED','実行条件の確認期限が切れました。');
  let auth=await getTrainingAuthorization(env.DB,owner,run,fp);
  if (!auth && await authorizeTrainingMcpSubmit(env.DB,owner,run,fp,control,now))
    auth=await getTrainingAuthorization(env.DB,owner,run,fp);
  if (!auth || auth.consumed_at!==null || auth.expires_at<=now || auth.control_plane_sha!==control ||
      auth.target_repository!==plan.repository || auth.target_sha!==plan.commit || auth.image_digest!==plan.image_digest ||
      auth.provider!==plan.provider || auth.provider_resource_id!==plan.provider_resource_id ||
      auth.gpu_count!==1 || auth.runtime_seconds!==plan.runtime_seconds || auth.max_cost_microusd!==0)
    return stop('TRAINING_AUTHORIZATION_REQUIRED','この計画の所有者認証を確認できません。');
  const claimed=await claimTrainingDispatch(env.DB,owner,run,fp,now,1000000,auth,1000000,reservation);
  if (!claimed) return stop('TRAINING_DISPATCH_NOT_RESERVED','既存の実験または実行制限を確認してください。');
  let state='uncertain';
  try {
    const context=await loadOwnerHfExecutionContext(env.DB,owner,run,fp);
    const {owner:boundOwner,...bound}=context;
    const receipt=await delegate(env,boundOwner,'training_submit',{...bound,owner_hf_evaluation_request:{},
      ...(token ? {source_token:token} : {})});
    if (await recordUnsentHfEvaluation(env.DB,context,receipt,Math.floor(Date.now()/1000))) {
      return readSavedState();
    }
    if (receipt?.run_id===run && receipt.plan_fingerprint===fp && receipt.state==='received') {
      state='submitted';
      if (await confirmHfCleanup(env,owner,run,fp,receipt.release_proof,Math.floor(Date.now()/1000)))
        return {schema_version:2,status:'ok',blocking_reason:null,next_allowed_actions:['training_status'],
          machine_state:{run_id:run,provider:plan.provider,state:'completed_gpu_unverified',cleanup_state:'confirmed'},
          human_summary:'評価結果を保存し、ZeroGPUの解放を確認しました。同じ実験の結果を取得してください。'};
    }
  } catch { /* Never replay an ambiguous submission. */ }
  return {schema_version:2,status:'pending',blocking_reason:null,next_allowed_actions:['training_status'],
    machine_state:{run_id:run,provider:plan.provider,state,cleanup_state:'unknown'},
    human_summary:state==='submitted'?'評価を受け付けました。同じ実験の結果を確認します。':
      '評価の受付は未確定です。再送せず、同じ実験を照合してください。'};
}
