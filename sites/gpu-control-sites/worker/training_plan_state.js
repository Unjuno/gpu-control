import {kaggleComputeReceipts,kaggleReleaseFields} from './kaggle_compute_evidence.js';
import {hasKaggleCompletion,kagglePhase,kaggleProgress,kaggleMachine,kaggleSummary} from './kaggle_progress.js';
import {runpodCapacityWait,runpodDispatchInventoryClear} from './owner_runpod_workers.js';
import {prepaidPlan,verifiedRunpodOffer,prepaidNotice} from './owner_runpod_prepaid.js';
import {kagglePlanGate} from './kaggle_isolation.js';
import {matchesRunpodRelease} from './owner_runpod_plan.js';
import {RUNPOD_ESTIMATE_NOTICE, unverifiedRunpodCost} from './owner_runpod_estimate.js';
import {readProviderObservation, readProviderResult, savedGpuObservation} from './training_stored_record.js';
import {hfPreflightConfigured} from './owner_hf_submit.js';
import {hfPreflightBlocker} from './owner_hf_submit_preflight.js';
import {HF_EVALUATOR_DIGEST} from './owner_hf_submit.js';
import {trainingControlPlaneSha} from './training_security_configuration.js';
import { getTrainingAuthorization, supportsMcpTrainingSubmit, trainingAuthorizationUrl } from "./training_authorization.js";
import { assessModalTrainingBudget, readProviderBudgetPolicy } from "./provider_budget_policy.js";
import { ownerTrainingAdmissionEnabled, ownerTrainingExecutionConfig } from "./training_runtime_profile.js";
import { mapTrainingConfiguration } from "./map_training_configuration.js";
import { ownerKaggleAdmissionConfigured, ownerKaggleLargeInputConfigured } from "./owner_kaggle_admission.js";
import { sha256Hex } from "./sha256.js";
import { validateOwnerHfResult } from "./owner_hf_result.js";
import {hfObservationSummary} from './owner_hf_cleanup.js';
import { readOwnerRunpodSubmissionState } from "./owner_runpod_submission_state.js";
import {ownerRunpodPipelineConfigured, runpodStorageReady} from "./owner_runpod_admission.js";

import { verifyOwnerRunpodEndpointAccess } from './owner_runpod_status_transport.js';
import { readOwnerRunpodOfferForPlan } from './owner_runpod_offer_reader.js';

async function runpodConfirmationQueue(env,plan) {
  try {
    const offer=await readOwnerRunpodOfferForPlan(env,{plan});
    if (!verifiedRunpodOffer(offer,plan)) return null;
    return await verifyOwnerRunpodEndpointAccess(env,{observeQueue:true,observeWorkers:true});
  } catch {return null;}
}

export const RECOVERABLE_CHECKPOINT_FAILURES = new Set([
  "TRAINING_RUNTIME_LIMIT", "TRAINING_OUTPUT_INVALID", "TRAINING_METRICS_MISSING", "TRAINING_PROCESS_SIGNALED",
]);

export async function trainingPlanState(env, owner, runId, cancel = false, isConfigured = () => true, cleanupProvider = null) {
  if (cleanupProvider && cancel) throw new Error("INVALID_ARGUMENTS");
  const db = env.DB;
  const mapConfig = mapTrainingConfiguration(env);
  const now = Math.floor(Date.now() / 1000);
  if (cancel) {
    await db.prepare(`UPDATE training_plans SET cancelled_at=?
      WHERE owner_id=? AND id=? AND cancelled_at IS NULL AND dispatch_claimed_at IS NULL AND expires_at>?`)
      .bind(now, owner, runId, now).run();
    await db.prepare(`UPDATE training_plans SET cancel_requested_at=?
      WHERE owner_id=? AND id=? AND cancel_requested_at IS NULL AND dispatch_claimed_at IS NOT NULL
        AND dispatch_rejection IS NULL AND cleanup_confirmed_at IS NULL`)
      .bind(now, owner, runId).run();
  }
  const row = await db.prepare(`SELECT fingerprint, plan_json, expires_at, cancelled_at, dispatch_claimed_at, dispatch_rejection,
      cleanup_confirmed_at, provider_result_json, provider_observation_json, cancel_requested_at
    FROM training_plans WHERE owner_id=? AND id=?`).bind(owner, runId).first();
  if (!row) throw new Error("RUN_NOT_FOUND");
  const providerResult = readProviderResult(row.provider_result_json);
  const storedObservation=readProviderObservation(row.provider_observation_json);
  // Terminal and release bindings belong to D1, including on malformed
  // records that cannot supply a stored result to the caller.
  const providerObservation=storedObservation ? Object.fromEntries(Object.entries(storedObservation)
    .filter(([k])=>!['kaggle_phase','runpod_release_binding','runpod_terminal_binding','compute_released_at','empty_since'].includes(k))) : null;
  let plan = {};
  try { plan = JSON.parse(row.plan_json) || {}; } catch {}
  // Scope recovery before any readiness check. Looking up an unrelated
  // prepared plan can otherwise request RunPod pricing and capacity.
  if (cleanupProvider && (plan.provider!==cleanupProvider || plan.execution_kind!=='owner_selected_python' ||
      row.dispatch_claimed_at==null || row.dispatch_rejection!=null)) {
    return {schema_version:2,status:'blocked',machine_state:{run_id:runId,provider_contacted:false},
      blocking_reason:'CLEANUP_TARGET_MISMATCH',next_allowed_actions:[],
      human_summary:'指定したサービスの提出済み実験と一致しません。外部への照会や再送はしていません。'};
  }
  const authorization = await getTrainingAuthorization(db, owner, runId, row.fingerprint);
  const runpodSubmission = plan.execution_kind === "owner_selected_python" && plan.provider === "runpod_gpu" &&
    row.dispatch_claimed_at !== null ? await readOwnerRunpodSubmissionState(db, owner, runId, row.fingerprint) : null;
  const unsentRunpod = plan.provider==='runpod_gpu' && plan.execution_kind==='owner_selected_python' &&
    ['OWNER_RUNPOD_SOURCE_ADMISSION_DISABLED','RUNPOD_DEPENDENCY_SIZE_EXCEEDED'].includes(row.dispatch_rejection);
  const exceeded=unsentRunpod && row.dispatch_rejection==='RUNPOD_DEPENDENCY_SIZE_EXCEEDED';
  const unsentHf = plan.provider==='huggingface_space' &&
    ['HF_SOURCE_PREPARATION_FAILED','HF_EXPIRED_BEFORE_SEND'].includes(row.dispatch_rejection);
  const state = providerResult ? providerResult.state
    : unsentHf || unsentRunpod ? 'blocked'
    : row.cancel_requested_at != null ? "cancel_requested"
    : providerObservation?.state ?? (runpodSubmission === "uncertain" ? "uncertain" : row.cancelled_at !== null ? "cancelled"
    : row.dispatch_rejection ? "blocked"
    : row.dispatch_claimed_at !== null ? "dispatching" : row.expires_at <= now ? "expired" : "prepared");
  const authorized = state === "prepared" && authorization?.authorized_at !== null &&
    authorization?.authorized_at !== undefined && authorization?.expires_at > now &&
    authorization?.consumed_at === null;
  const mcpSubmitAuthorization = supportsMcpTrainingSubmit(plan);
  const ownerSelected = plan.execution_kind === "owner_selected_python";
  const kaggleDraft = ownerSelected && plan.provider === "kaggle";
  const largeKaggleDraft = kaggleDraft && Object.hasOwn(plan, 'dataset_verification_runtime_seconds');
  const hfDraft = ownerSelected && plan.provider === "huggingface_space";
  const runpodDraft = ownerSelected && plan.provider === "runpod_gpu";
  const fundedRunpod = runpodDraft && matchesRunpodRelease(env,plan,now);
  const runpodQueue = fundedRunpod && state==='prepared' && !cancel && ownerRunpodPipelineConfigured(env) &&
    await runpodStorageReady(env.DB,plan) ? await runpodConfirmationQueue(env,plan) : null;
  const runpodWait = runpodQueue && runpodCapacityWait(runpodQueue);
  const admission = kaggleDraft ? ownerKaggleAdmissionConfigured(env) : hfDraft ?
    hfPreflightConfigured(env,plan,HF_EVALUATOR_DIGEST) && plan.control_plane_sha===trainingControlPlaneSha(env)
    : runpodDraft ? runpodDispatchInventoryClear(runpodQueue) : ownerSelected ? ownerTrainingAdmissionEnabled(env) : mapConfig.admission_enabled;
  const providerConfigured = isConfigured(env);
  const budgetPolicy = state === "prepared" ? await readProviderBudgetPolicy(db) : null;
  const monthlyLimit = runpodDraft ? ownerTrainingExecutionConfig(env).monthly_microusd : ownerSelected ? plan.monthly_budget_microusd : mapConfig.monthly_microusd;
  const budgetAssessment = budgetPolicy ? assessModalTrainingBudget(budgetPolicy, {
    maxCostMicrousd: hfDraft ? plan.control_reservation_microusd : runpodDraft ? plan.estimated_staging_cost_microusd : plan.max_cost_microusd, monthlyLimitMicrousd: monthlyLimit,
    requireRemaining: true, requireGpuAdmission: !kaggleDraft && !runpodDraft && !hfDraft,
  }) : null;
  const modalPolicyReady = budgetAssessment?.policyAvailable === true;
  const gpuAdmissionReady = kaggleDraft || runpodDraft || budgetAssessment?.gpuAdmissionEnabled === true;
  const runpodPolicy=budgetPolicy?.provider_budgets?.find(item=>item.provider==='runpod_gpu');
  const budgetWithinPolicy = budgetAssessment?.limitsSatisfied === true && (!runpodDraft ||
    runpodPolicy?.policy_available===true && Number.isSafeInteger(plan.max_cost_microusd) && plan.max_cost_microusd<=runpodPolicy.per_run_limit_microusd);
  const largeVerifierReady = !largeKaggleDraft || ownerKaggleLargeInputConfigured(env);
  const hfCreditReady = plan.control_reservation_microusd===undefined || budgetAssessment?.ready===true;
  const preflightLimit=kaggleDraft && state==='prepared' && admission ? (await kagglePlanGate(env,owner,runId,row.fingerprint,plan,now)).blocker
    : hfDraft && state==='prepared' && admission && plan.control_reservation_microusd!==undefined
    ? await hfPreflightBlocker(db,runId,now,row.expires_at)
    : runpodWait ? {...runpodWait,details:{submitted:false,suggested_poll_seconds:180}} : null;
  const submitAdmissionReady = !preflightLimit && (hfDraft ? admission && hfCreditReady : largeVerifierReady && admission && gpuAdmissionReady && budgetWithinPolicy);
  const readinessBlocker = state !== "prepared" ? null
    : !largeVerifierReady ? "OWNER_KAGGLE_VERIFIER_NOT_READY"
    : (hfDraft || runpodDraft || kaggleDraft) && !admission ? "OWNER_SELECTED_PROVIDER_NOT_READY"
    : hfDraft && !hfCreditReady ? "TRAINING_BUDGET_EXCEEDS_MODAL_PROVIDER_POLICY"
    : hfDraft ? (providerConfigured ? null : "TRAINING_PROVIDER_ADAPTER_NOT_CONFIGURED")
    : !modalPolicyReady ? "PROVIDER_BUDGET_POLICY_UNAVAILABLE"
    : !gpuAdmissionReady ? "MODAL_GPU_WORKLOAD_ADMISSION_DISABLED"
    : !budgetWithinPolicy ? "TRAINING_BUDGET_EXCEEDS_MODAL_PROVIDER_POLICY"
    : !admission ? (ownerSelected ? "OWNER_TRAINING_ADMISSION_DISABLED" : "MAP_TRAINING_ADMISSION_DISABLED")
    : !providerConfigured ? "TRAINING_PROVIDER_ADAPTER_NOT_CONFIGURED" : null;
  const savedKaggle=kaggleDraft && env.OWNER_KAGGLE_STOPPED_FENCE_ENABLED==='true' &&
    env.OWNER_KAGGLE_OUTPUT_READ_ENABLED==='true' && state==='completed_gpu_unverified' &&
    providerResult?.execution_kind==='owner_selected_python' && providerResult.exit_code===0 &&
    validMetrics(providerResult.metrics) && storedObservation?.kaggle_phase==='complete' &&
    storedObservation.state==='cleanup_pending' && !storedObservation.partial_result_reason &&
    row.cancel_requested_at==null && !row.dispatch_rejection &&
    await hasKaggleCompletion(db,owner,runId,row.fingerprint);
  const kaggleRelease=kaggleDraft && providerResult && storedObservation?.kaggle_phase==='complete' &&
      !row.dispatch_rejection && row.cancel_requested_at==null
    ? kaggleReleaseFields((await kaggleComputeReceipts(db,owner,[runId])).get(runId),row.fingerprint,providerResult) : {};
  const runpodEnd=runpodDraft && providerResult && ['completed_gpu_unverified','failed','cancelled'].includes(providerResult.state);
  const runpodGpu=runpodEnd && providerResult.runpod_tensor_observation ? savedGpuObservation({
    provider:plan.provider,run_id:runId,task:plan.manifest?.task,history_entrypoint:plan.manifest?.entrypoint
  },providerResult,row.fingerprint) : {};
  const runpodReleased=runpodEnd && row.cleanup_confirmed_at!==null;
  const runpodOutputs=runpodEnd && Array.isArray(providerResult.artifacts) ? providerResult.artifacts : [];
  const nextAllowedActions = runpodEnd ? [
    ...(!runpodReleased ? ['training_status'] : []),
    ...(runpodOutputs.filter(item=>typeof item?.path==='string' &&
      /(^|\/)(checkpoint|checkpoints)(\/|$)/i.test(item.path)).length===1 ? ['training_checkpoint'] : []),
    ...(runpodOutputs.length ? ['training_artifact'] : [])]
    : providerResult?.state === "completed_gpu_unverified" && row.cleanup_confirmed_at === null
    ? kaggleDraft && env.OWNER_KAGGLE_OUTPUT_READ_ENABLED === 'true'
      ? [...(savedKaggle ? [] : ["training_status"]), ...(providerResult.checkpoint ? ["training_checkpoint"] : []), ...(Array.isArray(providerResult.artifacts) && providerResult.artifacts.length ? ["training_artifact"] : [])]
      : ["training_status"]
    : providerResult
    ? [...(["succeeded", "completed_gpu_unverified"].includes(providerResult.state) ? [...((kaggleDraft || hfDraft) && plan.manifest?.task === 'evaluate' && !providerResult.checkpoint ? [] : ["training_checkpoint"]),
      ...(Array.isArray(providerResult.artifacts) && providerResult.artifacts.length ? ["training_artifact"] : [])]
      : (ownerSelected
        ? RECOVERABLE_CHECKPOINT_FAILURES.has(providerResult.failure_code) && validCheckpoint(providerResult.checkpoint)
        : providerResult.failure_code === "TRAINING_RUNTIME_LIMIT") ? ["training_checkpoint"] : [])]
    : state === 'cleanup_pending' && kaggleDraft && providerObservation?.partial_result_reason === 'CHECKPOINT_EXCEEDS_READ_LIMIT'
      ? ['training_status',
        ...(env.OWNER_KAGGLE_OUTPUT_READ_ENABLED === 'true' && env.OWNER_KAGGLE_PARTIAL_CHECKPOINT_READ_ENABLED === 'true'
          ? ['training_checkpoint'] : []),
        ...(env.OWNER_KAGGLE_EXPORT_RELEASE_ENABLED === 'true' && providerObservation?.checkpoint_state === 'unverified' &&
          /^[a-f0-9]{64}$/.test(providerObservation?.checkpoint_reported_sha256 || '') &&
          Number.isSafeInteger(providerObservation?.checkpoint_reported_size_bytes) &&
          providerObservation.checkpoint_reported_size_bytes > 0 && providerObservation.checkpoint_reported_size_bytes <= 1024**3
          ? ['training_checkpoint_export'] : [])]
    : state === "prepared" ? [...(submitAdmissionReady && providerConfigured && (authorized || mcpSubmitAuthorization) ? ["training_submit"] : []), "training_cancel"] : [];
  const pendingKaggle = kaggleDraft && preflightLimit;
  const expiredUnsent = state==='expired' && row.dispatch_claimed_at===null &&
    row.provider_result_json===null && row.provider_observation_json===null && row.cleanup_confirmed_at===null;
  if (pendingKaggle) nextAllowedActions.unshift("training_list");
  if (runpodWait) nextAllowedActions.unshift("training_status");
  return { schema_version: 2, status: unsentHf || unsentRunpod || pendingKaggle || runpodWait ? 'blocked' : "ok",
    human_summary: expiredUnsent ? 'この計画は未送信のまま失効しました。再送できません。同じ実験の実行履歴は別途確認してください。'
      : preflightLimit ? preflightLimit.summary : unsentRunpod ? (exceeded
      ? '依存パッケージが転送上限または申告サイズを超えたため、GPUには未送信です。CPU準備を停止し、一時データの削除を確認しました。準備費用の予約は維持します。'
      : 'RunPodの準備環境が無効のため開始せず、準備費用の予約を解放しました。')
      : unsentHf ? (row.dispatch_rejection==='HF_SOURCE_PREPARATION_FAILED'
      ? 'ソースの準備に失敗しました。ZeroGPUへは未送信で、GPUは起動していません。この計画は再送できません。'
      : '送信前に計画が失効しました。ZeroGPUの実行権は発行されていません。準備費用の予約は維持します。')
      : readinessBlocker === "OWNER_KAGGLE_VERIFIER_NOT_READY"
      ? "大きなDatasetの照合経路はまだ準備中です。この計画は送信できません。"
      : readinessBlocker === "OWNER_SELECTED_PROVIDER_NOT_READY"
      ? (runpodDraft ? (!fundedRunpod ? 'RunPodの計画は保存済みです。'+RUNPOD_ESTIMATE_NOTICE : "RunPodの実行環境を確認できないため送信できません。")
        : hfDraft ? "ZeroGPU評価計画は保存済みですが、quota、秘密情報の隔離と実行経路はまだ確認されていません。一部の契約では無料quota超過後にプリペイド残高を消費し得ます。"
        : "Kaggle計画は保存済みですが、quota、アカウント権限と実行経路はまだ確認されていません。")
      : readinessBlocker === "OWNER_TRAINING_ADMISSION_DISABLED"
      ? "保存済み計画は確認できましたが、owner-selected GPUの受付は停止中です。"
      : readinessBlocker === "MODAL_GPU_WORKLOAD_ADMISSION_DISABLED"
      ? "Modal GPUの共通受付ポリシーが停止中です。"
      : readinessBlocker === "PROVIDER_BUDGET_POLICY_UNAVAILABLE"
      ? "Modal計算ルート共通の予算ポリシーを確認できません。"
      : readinessBlocker === "TRAINING_PROVIDER_ADAPTER_NOT_CONFIGURED"
      ? "保存済み計画は確認できましたが、実行アダプターが設定されていません。"
      : runpodEnd ? (runpodGpu.gpu_observation
        ? `RunPodでCUDA行列積を${runpodGpu.gpu_observation.count}回確認し、結果を保存しました。`
        : state==='completed_gpu_unverified' ? 'RunPodの結果を保存しました。実GPUの使用は未確認です。'
        : state==='cancelled' ? 'RunPodの中止を確認しました。'
        : providerResult.provider_terminal_state==='timed_out' ? 'RunPodの実行は時間切れです。' : 'RunPodのジョブは失敗しました。')+
        (runpodReleased ? ' 待機・処理中のジョブと稼働ワーカーはゼロで、一時入力は削除済みです。保存データと最終料金は別途確認が必要です。'
          : state==='completed_gpu_unverified' ? '計算資源と一時入力の解放は未確認です。' : '')
      : kaggleRelease.resource_release_verified ? 'KaggleのVersion 1は終了しました。GPUの予約時間がゼロで、制御用処理も停止済みです。保存データは解放確認の対象外です。'
      : savedKaggle ? 'KaggleのVersion 1の結果を保存済みです。GPU予約の解放は未確認です。実験を再送する必要はありません。'
      : hfDraft && state === 'completed_gpu_unverified' ? hfObservationSummary({...providerResult,
          cleanup_state:row.cleanup_confirmed_at!==null?'confirmed':'unknown'})
      : state === "completed_gpu_unverified"
      ? "処理は終了しましたが、実GPUの使用は確認できていません。"
      : kaggleDraft && !providerResult && state===providerObservation?.state && kaggleSummary(storedObservation.kaggle_phase)
        || "保存済みの学習計画の状態です。",
    machine_state: { run_id: runId, state, execution_kind: plan.execution_kind || "map_training",
      plan_fingerprint: row.fingerprint,
      expires_at: row.expires_at, cancelled_at: row.cancelled_at, cancel_requested_at: row.cancel_requested_at ?? null,
      cleanup_state: row.dispatch_claimed_at === null || row.dispatch_rejection ? "not_required"
        : row.cleanup_confirmed_at !== null ? "confirmed" : "unknown",
      ...(providerResult?.runpod_tensor_observation ? Object.fromEntries(Object.entries(providerResult)
        .filter(([key])=>key!=='runpod_tensor_observation')) : providerResult || providerObservation || {}),
      ...runpodGpu,
      state,
      ...preflightLimit?.details,
      ...(expiredUnsent ? {submitted:false,resubmit_allowed:false} : {}),
      ...(unsentRunpod ? {provider:'runpod_gpu',submitted:false,resubmit_allowed:false,
        staging_cleanup_state:exceeded?'confirmed':'not_required',staging_reservation_retained:exceeded} : {}),
      ...(unsentHf ? {provider:'huggingface_space',submitted:false,resubmit_allowed:false,
        control_reservation_microusd:plan.control_reservation_microusd,
        staging_cleanup_state:row.dispatch_rejection==='HF_SOURCE_PREPARATION_FAILED'?'confirmed':'unknown'} : {}),
      ...(hfDraft && state === "prepared" ? { submission_preflight_available:submitAdmissionReady && providerConfigured && (authorized || mcpSubmitAuthorization), provider_cost_cap_verified: false, prepaid_credit_spend_possible: true } : {}),
      ...(runpodDraft && state === "prepared" ? {provider_cost_cap_verified:fundedRunpod && !prepaidPlan(plan),
        ...(prepaidPlan(plan)?{prepaid_account_bound_verified:fundedRunpod,exact_paid_plan_approval_required:true,
          ...(fundedRunpod?{billing_notice:prepaidNotice(plan)}:{})}:{}),provider_readiness:'unverified',
        ...(!fundedRunpod ? unverifiedRunpodCost() : {})} : {}),
      ...(runpodSubmission ? {provider_submission_state:runpodSubmission} : {}),
      ...(runpodEnd ? {provider:'runpod_gpu',resubmit_allowed:false,cleanup:runpodReleased?'confirmed':'unknown',
        cleanup_scope:'runpod_compute_and_staged_inputs',final_cost_verified:false,
        modal_volume_retention:'unverified',
        compute_cleanup_state:runpodReleased?'confirmed':'unknown',
        input_cleanup_state:runpodReleased?'confirmed':'pending',
        ...(state==='completed_gpu_unverified'?{provider_terminal_state:'completed'}:{})} : {}),
      ...(kaggleDraft ? {provider:'kaggle', ...kaggleMachine(plan.accelerator),...kaggleProgress(storedObservation),...kaggleRelease,
        ...(savedKaggle ? {result_source:'saved_kaggle_output',result_available:true,provider_poll_required:false} : {}),
        provider_dataset_version: 'unverified',
        input_integrity: 'runner_checks_before_execution_not_independently_verified',
        ...(state === 'prepared' ? {provider_readiness:'unverified',
          submission_preflight_available:submitAdmissionReady && providerConfigured && (authorized || mcpSubmitAuthorization)} : {}) } : {}),
      ...(kaggleDraft && (plan.kaggle_runtime_packages || plan.manifest?.kaggle_runtime_packages) ? {
        runtime_packages: plan.kaggle_runtime_packages || plan.manifest.kaggle_runtime_packages,
        runtime_package_provenance: 'provider_managed_version_check_required_not_hash_pinned',
        runtime_package_check: 'not_independently_verified',
        ambient_runtime_packages_visible: true } : {}),
      ...(state === "completed_gpu_unverified" ? { gpu_used: null, gpu_usage_evidence: "unverified" } : {}),
      authorization_state: state !== "prepared" ? "none" : !submitAdmissionReady ? "unavailable" : authorized ? "authorized" : "required",
      ...(!mcpSubmitAuthorization && submitAdmissionReady && providerConfigured && !authorized && state === "prepared"
        ? { authorization_url: trainingAuthorizationUrl(runId, row.fingerprint) } : {}),
      ...(row.dispatch_rejection ? { reason: row.dispatch_rejection } : {}) },
    next_allowed_actions: nextAllowedActions,
    blocking_reason: unsentHf || unsentRunpod ? row.dispatch_rejection : preflightLimit?.reason ?? readinessBlocker };
}

export async function persistTrainingProviderObservation(db, owner, runId, fingerprint, observation,
  { requireNoKaggleKernelClaim = false, requireNoKaggleKernelOnly = false, requireNotRunning = false, allowReplacePartial = false } = {}) {
  if (!observation || !["staging", "running", "cleanup_pending", "cancel_requested", "cancelled",
    "succeeded", "completed_gpu_unverified", "failed", "uncertain"].includes(observation.state) ||
      !Number.isInteger(observation.observed_at)) return false;
  const phase=kagglePhase(observation.state,observation.kaggle_phase);
  if (Object.hasOwn(observation,'kaggle_phase') && !phase) return false;
  const runpodTerminal = Object.hasOwn(observation,'provider_terminal_state');
  if (phase && runpodTerminal) return false;
  if (runpodTerminal && (observation.state !== 'cleanup_pending' ||
      !['completed','failed','timed_out','cancelled'].includes(observation.provider_terminal_state))) return false;
  const partial = observation.partial_result_reason === 'CHECKPOINT_EXCEEDS_READ_LIMIT';
  if (partial && (observation.state !== 'cleanup_pending' || observation.checkpoint_state !== 'unverified' ||
      !Number.isSafeInteger(observation.checkpoint_reported_size_bytes) || observation.checkpoint_reported_size_bytes < 1 ||
      typeof observation.checkpoint_reported_sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(observation.checkpoint_reported_sha256) ||
      observation.checkpoint_reported_size_bytes > 1024 ** 3 || !validMetrics(observation.metrics) ||
      Object.entries(observation.metrics.values).some(([key,item]) => !/^[A-Za-z][A-Za-z0-9_.-]{0,63}$/.test(key) ||
        !(typeof item === 'boolean' || typeof item === 'number' && Number.isFinite(item) ||
          typeof item === 'string' && new TextEncoder().encode(item).length <= 256)))) return false;
  const json = JSON.stringify({ state: observation.state, observed_at: observation.observed_at,
    ...(phase ? {kaggle_phase:phase}:{}),
    ...(runpodTerminal ? {provider_terminal_state:observation.provider_terminal_state} : {}),
    ...(partial ? {
      ...(observation.kaggle_process_sm_observed === true ? {kaggle_process_sm_observed:true} : {}), partial_result_reason:observation.partial_result_reason, checkpoint_state:'unverified',
      checkpoint_reported_size_bytes:observation.checkpoint_reported_size_bytes,
      checkpoint_reported_sha256:observation.checkpoint_reported_sha256, metrics:observation.metrics,
      gpu_used:null, gpu_usage_evidence:'unverified' } : {}) });
  if (new TextEncoder().encode(json).length > 32768) return false;
  const saved = await db.prepare(`UPDATE training_plans SET provider_observation_json=?
    WHERE owner_id=? AND id=? AND fingerprint=? AND dispatch_claimed_at IS NOT NULL
      AND CASE WHEN json_valid(plan_json) AND json_extract(plan_json,'$.provider')='runpod_gpu'
        THEN provider_result_json IS NULL AND cleanup_confirmed_at IS NULL ELSE 1 END
      ${phase ? `AND json_valid(plan_json) AND json_extract(plan_json,'$.provider')='kaggle'
        AND json_extract(plan_json,'$.execution_kind')='owner_selected_python'
        AND (provider_result_json IS NULL OR json_valid(provider_result_json))` : ''}
      ${runpodTerminal ? `AND provider_result_json IS NULL AND cleanup_confirmed_at IS NULL AND json_valid(plan_json)
        AND json_extract(plan_json, '$.provider')='runpod_gpu'
        AND json_extract(plan_json, '$.execution_kind')='owner_selected_python'` : ''}
      ${partial ? `AND provider_result_json IS NULL AND json_valid(plan_json)
        AND json_extract(plan_json, '$.provider')='kaggle'
        AND json_extract(plan_json, '$.execution_kind')='owner_selected_python'
        AND json_valid(provider_observation_json) AND json_extract(provider_observation_json, '$.state')='cleanup_pending'` : allowReplacePartial ? '' : `AND CASE WHEN json_valid(provider_observation_json)
          THEN COALESCE(json_extract(provider_observation_json, '$.partial_result_reason'), '') != 'CHECKPOINT_EXCEEDS_READ_LIMIT'
          ELSE 1 END`}
      ${requireNotRunning ? `AND provider_result_json IS NULL AND cleanup_confirmed_at IS NULL
        AND CASE WHEN json_valid(provider_observation_json)
          THEN COALESCE(json_extract(provider_observation_json, '$.state'), '') <> 'running' ELSE 1 END` : ""}
      ${requireNoKaggleKernelClaim ? `AND NOT EXISTS (SELECT 1 FROM owner_provider_operation_claims c
        WHERE c.plan_id=training_plans.id AND c.owner_id=training_plans.owner_id
          AND c.fingerprint=training_plans.fingerprint AND c.operation IN ('kaggle_dataset_create','kaggle_kernel_push'))` : ""}
      ${requireNoKaggleKernelOnly ? `AND NOT EXISTS (SELECT 1 FROM owner_provider_operation_claims c
        WHERE c.plan_id=training_plans.id AND c.owner_id=training_plans.owner_id
          AND c.fingerprint=training_plans.fingerprint AND c.operation='kaggle_kernel_push')` : ""}`)
    .bind(json, owner, runId, fingerprint).run();
  return (saved?.meta?.changes ?? saved?.changes ?? 0) > 0;
}

export { loadApprovedTrainingPlan } from "./training_approved_plan.js";


// Only persisted, owner-bound terminal evidence can authorize a read after
// the provider's shorter-lived journal has expired.
export async function loadApprovedTrainingResult(db, owner, runId, fingerprint, plan) {
  const row = await db.prepare(`SELECT fingerprint, dispatch_claimed_at, cleanup_confirmed_at, provider_result_json
    FROM training_plans WHERE owner_id=? AND id=?`).bind(owner, runId).first();
  if (!row || row.fingerprint !== fingerprint || row.dispatch_claimed_at == null ||
      row.cleanup_confirmed_at == null || plan?.execution_kind !== "owner_selected_python") return null;
  const result = readProviderResult(row.provider_result_json);
  if (!result || !["succeeded", "failed"].includes(result.state) ||
      (result.state === "failed" && (!RECOVERABLE_CHECKPOINT_FAILURES.has(result.failure_code) ||
        !validCheckpoint(result.checkpoint)))) return null;
  return { owner, run_id: runId, fingerprint, commit: plan.commit, image_id: plan.image_id,
    state: result.state, cleanup: "confirmed", checkpoint: result.checkpoint,
    ...(result.failure_code ? { failure_code: result.failure_code } : {}),
    ...(Array.isArray(result.artifacts) ? { artifacts: result.artifacts } : {}) };
}

const TERMINAL_TRAINING_STATES = new Set(["succeeded", "completed_gpu_unverified", "failed", "cancelled"]);
const PERSISTED_PROVIDER_RESULT_FIELDS = ["state", "execution_kind", "exit_code", "gpu_used", "gpu", "checkpoint", "metrics",
  "artifacts", "failure_code", "output", "output_truncated", "steps", "dataset", "run_name",
  "source_sha", "image_digest", "report_sha256", "hf_tensor_observation", "kaggle_process_sm_observed"];

function validDigest(value) {
  return typeof value === "string" && /^[a-f0-9]{64}$/.test(value);
}

function validCheckpoint(value) {
  return value && typeof value === "object" && !Array.isArray(value) &&
    value.filename === "checkpoint.pt" && Number.isInteger(value.size_bytes) &&
    value.size_bytes > 0 && value.size_bytes <= 1024 ** 3 && validDigest(value.sha256);
}

function validMapCheckpoint(value) {
  return value && typeof value === "object" && !Array.isArray(value) &&
    /^step-[0-9]{9}-[a-f0-9]{8}\.pt$/.test(value.filename || "") &&
    Number.isInteger(value.size_bytes) && value.size_bytes > 0 && value.size_bytes <= 1024 ** 3 &&
    validDigest(value.sha256);
}

function validMetrics(value) {
  return value && typeof value === "object" && !Array.isArray(value) &&
    value.filename === "metrics.json" && Number.isInteger(value.size_bytes) &&
    value.size_bytes > 0 && value.size_bytes <= 8192 && validDigest(value.sha256) &&
    value.values && typeof value.values === "object" && !Array.isArray(value.values) &&
    Object.keys(value.values).length > 0 && Object.keys(value.values).length <= 64;
}

async function validArtifacts(value) {
  if (!Array.isArray(value) || value.length > 14) return false;
  for (const item of value) {
    if (!item || typeof item !== "object" || Array.isArray(item) ||
        typeof item.path !== "string" || !item.path.startsWith("artifacts/") ||
        item.path.split("/").some((part) => !part || part === "." || part === ".." ||
          !/^[A-Za-z0-9_.-]+$/.test(part)) ||
        typeof item.artifact_id !== "string" || !validDigest(item.artifact_id) ||
        !Number.isInteger(item.size_bytes) || item.size_bytes < 1 || item.size_bytes > 256 * 1024 * 1024 ||
        !validDigest(item.sha256)) return false;
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(item.path));
    const artifactId = [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
    if (item.artifact_id !== artifactId) return false;
  }
  return true;
}

export async function persistTrainingTerminalResult(db, owner, runId, fingerprint, result, now,
    {allowHfEvaluation=false,expectedPlanJson=null} = {}) {
  if (!result || !TERMINAL_TRAINING_STATES.has(result.state) ||
      !["confirmed", "unknown"].includes(result.cleanup)) return false;
  const mapTraining = result.execution_kind === "map_training";
  if (result.kaggle_process_sm_observed !== undefined &&
      (result.kaggle_process_sm_observed !== true || result.execution_kind !== 'owner_selected_python' ||
       !['completed_gpu_unverified','failed'].includes(result.state))) return false;
  if (result.hf_tensor_observation!==undefined && allowHfEvaluation!==true) return false;
  const gpuUnverified = result.state === "completed_gpu_unverified";
  if (allowHfEvaluation === true && (!validDigest(result.report_sha256) || typeof expectedPlanJson !== 'string' ||
      new TextEncoder().encode(expectedPlanJson).length > 65536 ||
      await sha256Hex(JSON.stringify([owner,expectedPlanJson])) !== fingerprint)) return false;
  if (allowHfEvaluation === true) {
    try {
      const plan=JSON.parse(expectedPlanJson);
      const { execution_kind:kind,report_sha256:reportHash,hf_tensor_observation:observation,...wireResult }=result;
      if (kind !== 'owner_selected_python') return false;
      if (wireResult.state === 'failed' && wireResult.gpu_used === undefined) wireResult.gpu_used=null;
      await validateOwnerHfResult({owner,run_id:runId,plan_fingerprint:fingerprint,approved_plan:plan},
        {owner,run_id:runId,plan_fingerprint:fingerprint,source_commit:plan.commit,report_sha256:reportHash,result:wireResult,
          ...(observation===undefined ? {} : {tensor_observation:observation})});
    } catch { return false; }
  }
  if (result.report_sha256 !== undefined && (allowHfEvaluation !== true || !validDigest(result.report_sha256))) return false;
  if (gpuUnverified && (result.execution_kind !== "owner_selected_python" || result.gpu_used !== null ||
      result.gpu != null || result.failure_code != null)) return false;
  if (!mapTraining && result.checkpoint != null && !validCheckpoint(result.checkpoint)) return false;
  if (result.exit_code !== undefined && result.exit_code !== null &&
      (!Number.isInteger(result.exit_code) || result.exit_code < 0 || result.exit_code > 255)) return false;
  if (result.gpu_used !== undefined && typeof result.gpu_used !== "boolean" &&
      !(gpuUnverified && result.gpu_used === null)) return false;
  if (result.failure_code !== undefined && result.failure_code !== null &&
      (typeof result.failure_code !== "string" || result.failure_code.length > 128)) return false;
  if (result.output !== undefined && typeof result.output !== "string") return false;
  if (result.output_truncated !== undefined && typeof result.output_truncated !== "boolean") return false;
  if (result.artifacts !== undefined && !await validArtifacts(result.artifacts)) return false;
  if (result.state === "succeeded" && (result.gpu_used !== true ||
      (mapTraining
        ? (typeof result.steps !== "number" || !Number.isInteger(result.steps) || result.steps < 1 ||
          result.steps > 10_000_000 || !validMapCheckpoint(result.checkpoint) ||
          result.metrics !== undefined || (result.artifacts !== undefined && !await validArtifacts(result.artifacts)))
        : (result.exit_code !== 0 || !validCheckpoint(result.checkpoint) || !validMetrics(result.metrics) ||
          !await validArtifacts(result.artifacts))))) return false;
  if (gpuUnverified && (result.exit_code !== 0 || result.checkpoint != null && !validCheckpoint(result.checkpoint) ||
      !validMetrics(result.metrics) || !await validArtifacts(result.artifacts))) return false;
  const bounded = Object.fromEntries(PERSISTED_PROVIDER_RESULT_FIELDS
    .filter((key) => Object.hasOwn(result, key)).map((key) => [key, result[key]]));
  if (typeof bounded.output === "string" && new TextEncoder().encode(bounded.output).byteLength > 8192) return false;
  if (Object.hasOwn(bounded, "gpu") && bounded.gpu !== null) {
    const gpu = bounded.gpu;
    if (!gpu || typeof gpu !== "object" || Array.isArray(gpu) ||
        typeof gpu.name !== "string" || gpu.name.length > 256 ||
        !Array.isArray(gpu.capability) || gpu.capability.length !== 2 ||
        gpu.capability.some((part) => !Number.isInteger(part) || part < 0 || part > 100) ||
        gpu.cuda !== null && (typeof gpu.cuda !== "string" || gpu.cuda.length > 32)) return false;
    bounded.gpu = { name: gpu.name, capability: gpu.capability, cuda: gpu.cuda ?? null };
  }
  let json;
  try { json = JSON.stringify(bounded); } catch { return false; }
  if (typeof json !== "string" || new TextEncoder().encode(json).byteLength > 65536) return false;
  const saved = await db.prepare(`UPDATE training_plans SET
      provider_result_json=COALESCE(provider_result_json, ?),
      cleanup_confirmed_at=COALESCE(cleanup_confirmed_at, ?)
    WHERE owner_id=? AND id=? AND fingerprint=? AND dispatch_claimed_at IS NOT NULL
      AND (provider_result_json IS NULL OR provider_result_json=?)
      ${gpuUnverified ? `AND json_valid(plan_json) AND json_extract(plan_json, '$.provider')='${allowHfEvaluation === true ? "huggingface_space" : "kaggle"}' AND json_extract(plan_json, '$.execution_kind')='owner_selected_python'` : ""}
      ${allowHfEvaluation === true ? `AND plan_json=? AND json_valid(plan_json)
        AND dispatch_rejection IS NULL AND (cleanup_confirmed_at IS NULL OR provider_result_json IS NOT NULL)
        AND json_extract(plan_json, '$.provider')='huggingface_space'
        AND json_extract(plan_json, '$.execution_kind')='owner_selected_python'
        AND json_extract(plan_json, '$.manifest.task')='evaluate'
        AND EXISTS (SELECT 1 FROM training_authorizations a WHERE a.plan_id=training_plans.id
          AND a.owner_id=training_plans.owner_id AND a.fingerprint=training_plans.fingerprint
          AND a.authorized_by=training_plans.owner_id
          AND a.authorization_source IN ('site_owner_plan_confirmation','chatgpt_mcp_write_confirmation')
          AND a.decision_record_id='training-plan:' || training_plans.id || ':' || training_plans.fingerprint
          AND a.consumed_at=training_plans.dispatch_claimed_at AND a.authorized_at<=a.consumed_at
          AND a.consumed_at<a.expires_at AND a.target_repository=json_extract(plan_json,'$.repository')
          AND a.target_sha=json_extract(plan_json,'$.commit') AND a.control_plane_sha=json_extract(plan_json,'$.control_plane_sha')
          AND a.provider=json_extract(plan_json,'$.provider') AND a.image_digest=json_extract(plan_json,'$.image_digest')
          AND a.provider_resource_id=json_extract(plan_json,'$.provider_resource_id')
          AND a.gpu_count=json_extract(plan_json,'$.gpu_count') AND a.runtime_seconds=json_extract(plan_json,'$.runtime_seconds')
          AND a.max_cost_microusd=json_extract(plan_json,'$.max_cost_microusd'))` : ""}
      ${gpuUnverified && result.checkpoint == null ? "AND json_extract(plan_json, '$.manifest.task')='evaluate'" : ""}`)
    .bind(json, result.cleanup === "confirmed" ? now : null, owner, runId, fingerprint, json,
      ...(allowHfEvaluation === true ? [expectedPlanJson] : [])).run();
  return (saved?.meta?.changes ?? saved?.changes ?? 0) > 0;
}

// Only these reviewed pre-receipt runs are eligible. The adapter has already
// bound the request to the owner, run and fingerprint before observing Modal.
const LEGACY_MAP_BINDINGS = new Map([
  ["883d04c4476407d3805398401e275e010eaf23e8d15b6fc2f26eb7269cf13473", "95440cc402327e2de5d50ca8cd56665282d5a09fd5e8fbb50fc17f5f259cb677"],
  ["af018bf7bcb17369281b5631d2c1e4c56af386e0b8d52a8f608716cbf1e0bc0b", "87e47b9a2fe2d4eae4be4491f2bf25780b6cc454d90462fc2a61db8bf851c741"],
  ["feaf8210d0481591d475881e330d1255f3dbbed98131bb120d42957b9e4cd903", "98a0b53583b2f3021055b2989fbe2908c7dc8ae64ab1dc882e58d3aa34b28503"],
  ["4362be406a4d63ada33a79acdbc2b84f1c23d4d3250aad8c301fa4c262455805", "23ac7620e0abdda6c059b6ae1a0602514c1db8e4dbd0cc99a0db166bda35275d"],
]);

export async function recordLegacyCleanupEvidence(db, owner, runId, fingerprint, evidence, now) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${runId}:${fingerprint}`));
  const binding = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
  if (!LEGACY_MAP_BINDINGS.has(binding) || !evidence || evidence.kind !== "legacy_map_terminal_idle_v1" ||
      evidence.app_id !== "ap-51xbjlrZ5sK3IcfLp2kGVl" || evidence.function_id !== "fu-8YPXrdr9QSf7UBK4859fxd" ||
      evidence.call_id_sha256 !== LEGACY_MAP_BINDINGS.get(binding) || !Number.isInteger(evidence.observed_at) ||
      evidence.observed_at > now || evidence.observed_at < now - 30 ||
      [evidence.backlog, evidence.runners, evidence.running_inputs, evidence.app_containers].some((n) => n !== 0) ||
      evidence.historical_versions !== "unavailable") return false;
  const bounded = { kind: evidence.kind, observed_at: evidence.observed_at, app_id: evidence.app_id,
    function_id: evidence.function_id, call_id_sha256: evidence.call_id_sha256, backlog: 0, runners: 0,
    running_inputs: 0, app_containers: 0, historical_versions: "unavailable" };
  const saved = await db.prepare(`INSERT OR IGNORE INTO legacy_map_cleanup_evidence
    (owner_id, run_id, fingerprint, observed_at, evidence_json)
    SELECT owner_id, id, fingerprint, ?, ? FROM training_plans
    WHERE owner_id=? AND id=? AND fingerprint=? AND dispatch_claimed_at IS NOT NULL
      AND cleanup_confirmed_at IS NULL AND provider_result_json IS NOT NULL`)
    .bind(evidence.observed_at, JSON.stringify(bounded), owner, runId, fingerprint).run();
  return (saved?.meta?.changes ?? saved?.changes ?? 0) > 0;
}
