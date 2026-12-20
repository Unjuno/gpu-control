import { authorizeTrainingMcpSubmit, getTrainingAuthorization } from './training_authorization.js';
import { assessModalTrainingBudget, readProviderBudgetPolicy } from './provider_budget_policy.js';
import { claimTrainingDispatch } from './training_dispatch_claim.js';
import { OWNER_TRAINING_MAX_MONTHLY_MICROUSD, OWNER_KAGGLE_UPLOAD_SECONDS, OWNER_KAGGLE_KERNEL_PUSH_SECONDS, OWNER_KAGGLE_LARGE_DATASET_MAX_BYTES, OWNER_KAGGLE_LEGACY_LARGE_DATASET_MAX_BYTES, ownerKaggleSandboxEstimates } from './training_policy.js';
import { ownerTrainingExecutionConfig } from './training_runtime_profile.js';
import { previewTrainingPlan } from './training_preview.js';
import { canonicalJson } from './canonical_json.js';
import { reserveOwnerKaggleStatus } from './owner_kaggle_receipt.js';
import { recordOwnerKaggleStageRejection } from './owner_kaggle_rejection.js';
import { ownerKaggleAdmissionConfigured, ownerKaggleLargeInputConfigured } from './owner_kaggle_admission.js';

const blocked = (runId, reason, summary) => ({ schema_version: 2, status: 'blocked',
  human_summary: summary, machine_state: { run_id: runId }, next_allowed_actions: ['training_status'], blocking_reason: reason });

/** Submit one already persisted, exact plan. This stage never starts Kaggle GPU.
 * Admission remains closed until the preview and adapter establish real quota,
 * identity and cost evidence. A lost response must be recovered by status. */
export async function submitOwnerKaggleStage(env, owner, runId, fingerprint, plan, controlPlaneSha,
    delegate, isConfigured, getSourceToken) {
  const now = Math.floor(Date.now() / 1000);
  const config = ownerTrainingExecutionConfig(env);
  if (env.OWNER_KAGGLE_RELEASE_ENABLED !== 'true' || env.OWNER_KAGGLE_ADMISSION_ENABLED !== 'true' || !isConfigured(env))
    return blocked(runId, 'OWNER_KAGGLE_ADMISSION_DISABLED', 'Kaggle実験の受付はまだ有効ではありません。');
  if (!ownerKaggleAdmissionConfigured(env))
    return blocked(runId, 'OWNER_KAGGLE_PIPELINE_NOT_READY', 'Kaggleの送信または結果取得が未準備のため、ソース準備も開始しません。');
  const largeInput = Object.hasOwn(plan, 'dataset_verification_runtime_seconds');
  if (largeInput && !ownerKaggleLargeInputConfigured(env))
    return blocked(runId, 'OWNER_KAGGLE_VERIFIER_NOT_READY', '大きなDatasetの照合経路はまだ準備中です。実験は開始していません。');
  const stageImage = env.OWNER_KAGGLE_STAGE_IMAGE_ID;
  const budget = plan.max_cost_microusd;
  const estimates = ownerKaggleSandboxEstimates(config.staging_hourly_microusd,
    largeInput ? plan.dataset_verification_runtime_seconds : 0, plan.dataset_upload_runtime_seconds);
  const expectedEstimate = estimates?.staging;
  if (plan.execution_kind !== 'owner_selected_python' || plan.provider !== 'kaggle' ||
      plan.control_plane_sha !== controlPlaneSha || plan.provider_resource_id !== 'gpu-control-provider-adapter/owner_kaggle_stage' ||
      typeof stageImage !== 'string' || !/^im-[A-Za-z0-9]{8,128}$/.test(stageImage) || plan.image_digest !== stageImage ||
      !/^[A-Za-z0-9][A-Za-z0-9_-]{0,49}$/.test(plan.kaggle_owner || '') ||
      !Number.isSafeInteger(plan.provider_max_cost_microusd) || plan.provider_max_cost_microusd !== 0 ||
      plan.paid_fallback_allowed !== false || plan.gpu_count !== 1 ||
      !Number.isSafeInteger(budget) || budget < 1 || budget > 1_000_000 ||
      plan.staging_max_cost_microusd !== budget || plan.staging_runtime_seconds !== 600 ||
      plan.staging_cpu_cores !== 1 || plan.staging_memory_mib !== 1024 ||
      !Number.isSafeInteger(config.staging_hourly_microusd) || config.staging_hourly_microusd < 1 ||
      plan.staging_hourly_microusd !== config.staging_hourly_microusd ||
      !Number.isSafeInteger(plan.estimated_staging_cost_microusd) || plan.estimated_staging_cost_microusd !== expectedEstimate ||
      (largeInput ? plan.dataset_upload_runtime_seconds !== 300 || plan.dataset_verification_runtime_seconds !== 300 ||
        ![OWNER_KAGGLE_LARGE_DATASET_MAX_BYTES, OWNER_KAGGLE_LEGACY_LARGE_DATASET_MAX_BYTES].includes(plan.dataset_source_wheel_bytes_limit) :
        plan.dataset_upload_runtime_seconds !== OWNER_KAGGLE_UPLOAD_SECONDS || Object.hasOwn(plan,'dataset_source_wheel_bytes_limit')) ||
      plan.kernel_push_runtime_seconds !== OWNER_KAGGLE_KERNEL_PUSH_SECONDS ||
      !Number.isSafeInteger(plan.estimated_total_sandbox_cost_microusd) ||
      plan.estimated_total_sandbox_cost_microusd !== estimates?.total || estimates.total > budget || plan.quote_expires_at !== config.quote_expires_at ||
      !Number.isSafeInteger(plan.quote_expires_at) || plan.quote_expires_at <= now || plan.quote_expires_at > now + 30 * 86400 ||
      !Number.isSafeInteger(plan.monthly_budget_microusd) || plan.monthly_budget_microusd !== config.monthly_microusd ||
      plan.monthly_budget_microusd < 1 || plan.monthly_budget_microusd > OWNER_TRAINING_MAX_MONTHLY_MICROUSD) {
    return blocked(runId, 'OWNER_KAGGLE_PLAN_INVALID', '無料GPUと準備費用の条件を確認できません。');
  }
  const assessment = assessModalTrainingBudget(await readProviderBudgetPolicy(env.DB), {
    maxCostMicrousd: budget, monthlyLimitMicrousd: plan.monthly_budget_microusd,
    monthlyMaximumMicrousd: OWNER_TRAINING_MAX_MONTHLY_MICROUSD, requireRemaining: true,
    requireGpuAdmission: false,
  });
  if (!assessment.ready) return blocked(runId, assessment.blocker || 'PROVIDER_BUDGET_POLICY_UNAVAILABLE',
    '準備処理の予算枠を確認できません。');

  let token, preview, readiness;
  try {
    token = await getSourceToken(plan.repository);
    if (token != null && (typeof token !== 'string' || !/^[\x21-\x7e]{20,4096}$/.test(token))) {
      return blocked(runId, 'TRAINING_SOURCE_TOKEN_INVALID', 'リポジトリの読取認証を確認できません。');
    }
    const overlay = plan.experiment_overlay;
    const inline = overlay ? {experiment_manifest:JSON.parse(overlay.manifest_json),dependency_lock_text:overlay.lock_text} : {};
    preview = await previewTrainingPlan(env, owner, { provider: 'kaggle', registration_id: plan.registration_id,
      execution_spec_id: plan.execution_spec_id, runtime_seconds: plan.runtime_seconds, max_cost_microusd: 0,
      ...inline,
      ...(plan.kaggle_runtime_package_names ? {kaggle_runtime_package_names:plan.kaggle_runtime_package_names} : {}) }, async () => token);
    // Cap control-function calls even when readiness remains unavailable. The
    // call-count guard is not a dollar-denominated billing ceiling.
    await reserveOwnerKaggleStatus(env.DB, now);
    readiness = (await delegate(env, owner, 'experiment_capabilities',
      { owner_kaggle_readiness: { runtime_seconds: plan.runtime_seconds } }))?.machine_state?.owner_kaggle_stage;
  } catch { return blocked(runId, 'OWNER_KAGGLE_READINESS_UNAVAILABLE', 'ソースまたはKaggleの利用条件を確認できません。'); }
  const candidate = preview?.machine_state?.candidate_plan;
  if (preview?.blocking_reason !== 'OWNER_SELECTED_PROVIDER_NOT_READY' || !candidate ||
      ['repository', 'commit', 'execution_spec_id', 'manifest_sha256', 'lock_sha256', 'dependencies_lock', 'runtime_seconds', 'accelerator']
        .some((key) => candidate[key] !== plan[key]) ||
      !Array.isArray(plan.command) || canonicalJson(plan.command) !== canonicalJson(['python',candidate.entrypoint,...candidate.arguments]) ||
      (plan.kaggle_runtime_package_names && (canonicalJson(plan.kaggle_runtime_package_names) !== canonicalJson(candidate.kaggle_runtime_package_names) ||
        canonicalJson(plan.kaggle_runtime_packages) !== canonicalJson(candidate.runtime_packages))) ||
      (plan.experiment_overlay && canonicalJson(plan.experiment_overlay) !== canonicalJson(candidate.experiment_overlay)) ||
      canonicalJson(preview.machine_state.manifest) !== canonicalJson(plan.manifest)) {
    return blocked(runId, 'TRAINING_PLAN_EXPIRED', '固定commitの実験条件が計画と一致しません。');
  }
  if (readiness?.dataset_sender_ready !== true || readiness?.kernel_sender_ready !== true ||
      readiness?.output_reader_ready !== true || largeInput && readiness?.verifier_sender_ready !== true)
    return blocked(runId, 'OWNER_KAGGLE_PIPELINE_NOT_READY', 'Kaggleの送信または結果取得が未準備のため、ソース準備も開始しません。');
  if (readiness?.credential_state === 'rate_limited') {
    const result = blocked(runId, 'KAGGLE_CREDENTIAL_RATE_LIMITED',
      'Kaggleの認証要求が一時的に制限されています。実験は開始していません。時間を置いて同じ計画を再確認してください。');
    if (Number.isSafeInteger(readiness.credential_retry_after_seconds) &&
        readiness.credential_retry_after_seconds >= 1 && readiness.credential_retry_after_seconds <= 3600)
      result.machine_state.retry_after_seconds = readiness.credential_retry_after_seconds;
    if (['generate','introspect','unknown'].includes(readiness.credential_rate_limit_operation))
      result.machine_state.rate_limit_operation = readiness.credential_rate_limit_operation;
    return result;
  }
  if (readiness?.scratch_state === 'unavailable')
    return blocked(runId, 'OWNER_KAGGLE_SCRATCH_UNAVAILABLE',
      'Kaggle照会用の安全な一時領域を確保できません。実験は開始していません。');
  if (readiness?.quota_state === 'insufficient') return blocked(runId, 'KAGGLE_GPU_QUOTA_INSUFFICIENT',
    'KaggleのGPU利用枠が指定時間に足りません。実験は開始していません。');
  if (readiness?.quota_state === 'unknown') return blocked(runId, 'KAGGLE_GPU_QUOTA_UNAVAILABLE',
    'KaggleのGPU利用枠を確認できません。実験は開始していません。');
  // The alternative role is deliberately identified as account-wide. It is
  // accepted only when both deployments opt into the isolated, short-lived
  // control-worker boundary and the adapter has verified the actual token.
  // Neither credential mode proves that a future provider write will succeed.
  const exactScopes = readiness?.personal_dataset_scopes_verified === true &&
    readiness?.personal_kernel_scopes_verified === true;
  const isolatedEphemeralAdmin = env.OWNER_KAGGLE_EPHEMERAL_ADMIN_ENABLED === 'true' &&
    readiness?.credential_mode === 'trusted_ephemeral_admin' &&
    readiness?.trusted_ephemeral_admin_verified === true;
  if (readiness?.admission_enabled !== true || readiness?.free_quota_available !== true ||
      readiness?.account !== plan.kaggle_owner || readiness?.personal_namespace_verified !== true ||
      (!exactScopes && !isolatedEphemeralAdmin) ||
      readiness?.stage_image_digest !== stageImage ||
      readiness?.control_plane_sha !== controlPlaneSha) {
    return blocked(runId, 'OWNER_KAGGLE_READINESS_UNAVAILABLE', 'Kaggle無料枠または準備環境を現在確認できません。');
  }
  let auth = await getTrainingAuthorization(env.DB, owner, runId, fingerprint);
  if (!auth || auth.expires_at <= now || auth.consumed_at !== null) {
    if (await authorizeTrainingMcpSubmit(env.DB, owner, runId, fingerprint, controlPlaneSha, now))
      auth = await getTrainingAuthorization(env.DB, owner, runId, fingerprint);
  }
  if (!auth || !['site_owner_plan_confirmation', 'chatgpt_mcp_write_confirmation'].includes(auth.authorization_source) ||
      auth.authorized_by !== owner || auth.control_plane_sha !== controlPlaneSha ||
      auth.decision_record_id !== `training-plan:${runId}:${fingerprint}` || auth.target_repository !== plan.repository ||
      auth.target_sha !== plan.commit || auth.image_digest !== plan.image_digest || auth.provider !== plan.provider ||
      auth.provider_resource_id !== plan.provider_resource_id || auth.gpu_count !== plan.gpu_count ||
      auth.runtime_seconds !== plan.runtime_seconds || auth.max_cost_microusd !== budget ||
      auth.authorized_at === null || auth.expires_at <= now || auth.consumed_at !== null) {
    return blocked(runId, 'TRAINING_AUTHORIZATION_REQUIRED', 'この実験計画の所有者認証を確認できません。');
  }
  // The one historical Modal cancellation can coexist with Kaggle only
  // when the authenticated adapter still enforces the GPU start fence.
  // The atomic claim independently checks the exact owner, run and evidence.
  let kaggleLegacyGpuFenceVerified = false;
  try {
    const pending = await env.DB.prepare(`SELECT id FROM training_plans
      WHERE owner_id=? AND id='a99f535884854069b39b332e32290c0b'
        AND cancel_requested_at IS NOT NULL AND cleanup_confirmed_at IS NULL
        AND dispatch_claimed_at IS NOT NULL AND dispatch_rejection IS NULL`).bind(owner).first();
    if (pending) {
      const caps = await delegate(env, owner, 'experiment_capabilities', {});
      kaggleLegacyGpuFenceVerified =
        caps?.status === 'ok' && caps.machine_state?.owner_selected_training?.legacy_cancel_gpu_fence_v1 === true;
    }
  } catch { /* Without proof the normal exclusive lease applies. */ }
  const claimed = await claimTrainingDispatch(env.DB, owner, runId, fingerprint, now,
    plan.monthly_budget_microusd, auth, OWNER_TRAINING_MAX_MONTHLY_MICROUSD,
    { kind: 'owner_kaggle_stage', kaggleLegacyGpuFenceVerified, source: 'owner_selected_training', requestedMicrousd: budget,
      kaggleStoppedFenceReady: env.OWNER_KAGGLE_STOPPED_FENCE_ENABLED === 'true' });
  if (!claimed) {
    // A previous owner run is a possible reason, not proof that the budget or
    // another gate passed. Give the agent a handle to inspect without another
    // run submission or asking the user to copy an internal identifier.
    let previous = null;
    try {
      previous = await env.DB.prepare(`SELECT id FROM training_plans WHERE owner_id=? AND id<>?
        AND dispatch_claimed_at IS NOT NULL AND dispatch_rejection IS NULL AND cleanup_confirmed_at IS NULL
        ORDER BY dispatch_claimed_at,id LIMIT 1`).bind(owner,runId).first();
    } catch { /* The generic blocked result remains safe if lookup fails. */ }
    return { ...blocked(runId, 'TRAINING_DISPATCH_NOT_RESERVED', previous
      ? '実験または準備費用の枠を確保できませんでした。前の実験の状態も確認してください。'
      : '実験または準備費用の枠を確保できませんでした。'),
      ...(previous && /^[0-9a-f]{32}$/.test(previous.id) ? {
        machine_state: {run_id:runId,possible_previous_run_id:previous.id},
        next_allowed_actions:['training_status','training_list'] } : {}) };
  }
  const authorization = { ...auth, owner, run_id: runId, plan_fingerprint: fingerprint };
  delete authorization.consumed_at;
  let state = 'uncertain';
  try {
    const value = await delegate(env, owner, 'training_submit', { run_id: runId, plan_fingerprint: fingerprint,
      plan: { ...plan, run_id: runId }, authorization, authorization_expires_at: auth.expires_at,
      ...(token ? { source_token: token } : {}) });
    if (value?.state === 'staging') state = 'staging';
    else if (value?.state === 'blocked' && ['OWNER_KAGGLE_STAGE_IMAGE_MISMATCH', 'OWNER_KAGGLE_PIPELINE_NOT_READY'].includes(value.reason) &&
        await recordOwnerKaggleStageRejection(env.DB, owner, runId, fingerprint, value.reason)) {
      return blocked(runId, value.reason, '準備環境または後続経路が利用できないため、実験を開始せず予算枠を戻しました。');
    }
  } catch { /* Stage creation may have succeeded; recover the same run. */ }
  return { schema_version: 2, status: 'pending', human_summary: 'ソース準備の状態を確認します。',
    machine_state: { run_id: runId, state }, next_allowed_actions: ['training_status'], blocking_reason: null };
}
