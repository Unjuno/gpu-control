import { TRAINING_CANCELLABLE_STATES }
  from "./provider_lifecycle_contract.js";
import { getTrainingAuthorization, supportsSitesNativeTrainingSubmit, trainingAuthorizationUrl } from "./training_authorization.js";
import { assessModalTrainingBudget, readProviderBudgetPolicy } from "./provider_budget_policy.js";
import { readModalGpuWorkloadAdmission } from "./modal_gpu_policy.js";
import { ownerTrainingAdmissionEnabled } from "./training_runtime_profile.js";
import { mapTrainingConfiguration } from "./map_training_configuration.js";
import { projectTrainingRun } from "./training_run_projection.js";
import { parseJsonText, parseJsonTextOrNull } from "./json_codec.js";

export async function trainingPlanState(env, owner, runId, cancel = false, isConfigured = () => true,
  authMethod = null) {
  const db = env.DB;
  const mapConfig = mapTrainingConfiguration(env);
  const now = Math.floor(Date.now() / 1000);
  if (cancel) {
    await db.prepare(`UPDATE training_plans SET cancelled_at=?
      WHERE owner_id=? AND id=? AND cancelled_at IS NULL AND dispatch_claimed_at IS NULL AND expires_at>?`)
      .bind(now, owner, runId, now).run();
  }
  const row = await db.prepare(`SELECT fingerprint, plan_json, expires_at, cancelled_at, dispatch_claimed_at, dispatch_rejection,
      cleanup_confirmed_at, provider_result_json, provider_observation_json
    FROM training_plans WHERE owner_id=? AND id=?`).bind(owner, runId).first();
  if (!row) throw new Error("RUN_NOT_FOUND");
  const outcome = projectTrainingRun(row, now);
  const providerResult = outcome.provider_result;
  const observation = outcome.observation;
  const authorization = await getTrainingAuthorization(db, owner, runId, row.fingerprint);
  const state = outcome.state;
  const authorized = state === "prepared" && authorization?.authorized_at !== null &&
    authorization?.authorized_at !== undefined && authorization?.expires_at > now &&
    authorization?.consumed_at === null;
  const plan = parseJsonTextOrNull(row.plan_json) ?? {};
  const sitesNativeAuthorization = authMethod === "chatgpt_sites" && supportsSitesNativeTrainingSubmit(plan);
  const ownerSelected = plan.execution_kind === "owner_selected_python";
  const admission = ownerSelected ? ownerTrainingAdmissionEnabled(env) : mapConfig.admission_enabled;
  const providerConfigured = isConfigured(env);
  const [budgetPolicy, gpuWorkloadAdmission] = state === "prepared"
    ? await Promise.all([readProviderBudgetPolicy(db), readModalGpuWorkloadAdmission(db, env)])
    : [null, null];
  const monthlyLimit = ownerSelected ? plan.monthly_budget_microusd : mapConfig.monthly_microusd;
  const budgetAssessment = budgetPolicy ? assessModalTrainingBudget(budgetPolicy, {
    maxCostMicrousd: plan.max_cost_microusd, monthlyLimitMicrousd: monthlyLimit,
    requireRemaining: true,
  }) : null;
  const modalPolicyReady = budgetAssessment?.policyAvailable === true;
  const gpuAdmissionReady = gpuWorkloadAdmission?.enabled === true;
  const budgetWithinPolicy = budgetAssessment?.limitsSatisfied === true;
  const submitAdmissionReady = admission && gpuAdmissionReady && budgetWithinPolicy;
  const readinessBlocker = state !== "prepared" ? null
    : !modalPolicyReady ? "PROVIDER_BUDGET_POLICY_UNAVAILABLE"
    : !gpuWorkloadAdmission?.available ? "MODAL_GPU_WORKLOAD_ADMISSION_POLICY_UNAVAILABLE"
    : !gpuAdmissionReady ? "MODAL_GPU_WORKLOAD_ADMISSION_DISABLED"
    : !budgetWithinPolicy ? "TRAINING_BUDGET_EXCEEDS_MODAL_PROVIDER_POLICY"
    : !admission ? (ownerSelected ? "OWNER_TRAINING_ADMISSION_DISABLED" : "MAP_TRAINING_ADMISSION_DISABLED")
    : !providerConfigured ? "TRAINING_PROVIDER_ADAPTER_NOT_CONFIGURED" : null;
  const nextAllowedActions = providerResult && row.cleanup_confirmed_at !== null
    ? [...(providerResult.state === "succeeded" ? ["training_checkpoint",
      ...(Array.isArray(providerResult.artifacts) && providerResult.artifacts.length ? ["training_artifact"] : [])]
      : providerResult.failure_code === "TRAINING_RUNTIME_LIMIT" ? ["training_checkpoint"] : [])]
    : state === "cleanup_pending" ? ["training_status"]
    : state === "cancel_requested" ? ["training_status"]
    : TRAINING_CANCELLABLE_STATES.includes(state) ? ["training_status", "training_cancel"]
    : state === "prepared" ? [...(submitAdmissionReady && providerConfigured && (authorized || sitesNativeAuthorization) ? ["training_submit"] : []), "training_cancel"] : [];
  return { schema_version: 2, status: "ok",
    human_summary: readinessBlocker === "OWNER_TRAINING_ADMISSION_DISABLED"
      ? "保存済み計画は確認できましたが、owner-selected GPUの受付は停止中です。"
      : readinessBlocker === "MODAL_GPU_WORKLOAD_ADMISSION_DISABLED"
      ? "Modal GPUの共通受付ポリシーが停止中です。"
      : readinessBlocker === "MODAL_GPU_WORKLOAD_ADMISSION_POLICY_UNAVAILABLE"
      ? "Modal GPU workload受付ポリシーを確認できません。"
      : readinessBlocker === "PROVIDER_BUDGET_POLICY_UNAVAILABLE"
      ? "Modal計算ルート共通の予算ポリシーを確認できません。"
      : readinessBlocker === "TRAINING_PROVIDER_ADAPTER_NOT_CONFIGURED"
      ? "保存済み計画は確認できましたが、実行アダプターが設定されていません。"
      : row.dispatch_rejection === "TRAINING_ADMISSION_DISABLED"
      ? "学習プロバイダーの受付が停止されたため、実行されませんでした。"
      : row.dispatch_rejection === "TRAINING_AUTHORIZATION_EXPIRED"
      ? "実行確認の有効期限が切れたため、実行されませんでした。"
      : "保存済みの学習計画の状態です。",
    machine_state: { run_id: runId, state, execution_kind: plan.execution_kind || "map_training",
      plan_fingerprint: row.fingerprint,
      expires_at: row.expires_at, cancelled_at: row.cancelled_at,
      cleanup_state: outcome.cleanup_state,
      ...(outcome.execution_state ? { execution_state: outcome.execution_state } : {}),
      ...(providerResult && row.cleanup_confirmed_at !== null ? providerResult : {}),
      authorization_state: state !== "prepared" ? "none" : !submitAdmissionReady ? "unavailable" : authorized ? "authorized" : "required",
      ...(!sitesNativeAuthorization && submitAdmissionReady && providerConfigured && !authorized && state === "prepared"
        ? { authorization_url: trainingAuthorizationUrl(runId, row.fingerprint) } : {}),
      ...(row.dispatch_rejection ? { reason: row.dispatch_rejection } : {}) },
    next_allowed_actions: nextAllowedActions,
    blocking_reason: readinessBlocker || row.dispatch_rejection || null };
}

export async function loadApprovedTrainingPlan(db, owner, runId, fingerprint) {
  const row = await db.prepare(`SELECT plan_json, fingerprint, dispatch_claimed_at
    FROM training_plans WHERE owner_id=? AND id=?`).bind(owner, runId).first();
  if (!row || row.fingerprint !== fingerprint || row.dispatch_claimed_at === null) {
    throw new Error("RUN_NOT_FOUND");
  }
  let plan;
  try { plan = parseJsonText(row.plan_json); } catch { throw new Error("TRAINING_PLAN_INVALID"); }
  if (!plan || typeof plan !== "object" || Array.isArray(plan)) throw new Error("TRAINING_PLAN_INVALID");
  return { ...plan, run_id: runId };
}
