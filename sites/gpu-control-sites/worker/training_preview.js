import {prepaidPlan,prepaidNotice} from './owner_runpod_prepaid.js';
import { findOwnedTrainingSource, getOwnedTrainingSource } from "./training_source.js";
import { previewModalOwnerTrainingPlan } from "./modal_owner_training_plan.js";
import { previewMapTrainingPlan } from "./map_training_plan.js";
import { assessModalTrainingBudget, readProviderBudgetPolicy } from "./provider_budget_policy.js";
import { MAP_TRAINING_MAX_COST_MICROUSD, MAP_TRAINING_MAX_RUNTIME_SECONDS,
  OWNER_TRAINING_MAX_COST_MICROUSD, OWNER_TRAINING_MAX_MONTHLY_MICROUSD,
  MAP_TRAINING_MAX_MONTHLY_MICROUSD } from "./training_policy.js";
import { ownerTrainingExecutionConfig } from "./training_runtime_profile.js";
import { mapTrainingConfiguration } from "./map_training_configuration.js";
import { inspectOwnerFreePlan } from "./free_owner_training_plan.js";
import { resolveOwnerEvaluationCheckpoint } from "./owner_evaluation_checkpoint.js";
import { buildOwnerKagglePlan } from "./owner_kaggle_plan.js";
import { inspectOwnerRunpodSource, addOwnerRunpodAccessEvidence } from "./owner_runpod_preview.js";
import { buildOwnerRunpodDraft } from "./owner_runpod_plan.js";
import {RUNPOD_ESTIMATE_NOTICE, unverifiedRunpodCost, runpodDependencyTransfer, describeRunpodTransfer} from './owner_runpod_estimate.js';

/** Resolve an owner source and build the currently supported exact plan. */
export async function previewTrainingPlan(env, owner, args, getSourceToken = async () => null, {probeRunpodAccess=true}={}) {
  // Do not silently route a new or unsupported explicit provider to Modal.
  // The public schema rejects unknown providers too, but internal callers must
  // have the same boundary until a provider-specific execution lane exists.
  if (args.provider !== undefined && !['modal', 'kaggle', 'huggingface_space', 'runpod_gpu'].includes(args.provider)) {
    return { schema_version: 2, status: 'blocked', blocking_reason: 'OWNER_SELECTED_PROVIDER_NOT_READY',
      human_summary: '指定されたプロバイダーでのリポジトリ実行はまだ利用できません。別のプロバイダーには切り替えていません。',
      machine_state: { provider: args.provider, paid_fallback_allowed: false }, next_allowed_actions: [] };
  }
  if (args.provider === 'runpod_gpu') {
    if (!env.DB || typeof env.DB.prepare !== 'function') return {schema_version:2,status:'blocked',
      blocking_reason:'OWNER_RUNPOD_ADAPTER_NOT_READY',human_summary:'RunPodの独自リポジトリ実行はまだ準備中です。',
      machine_state:{provider:'runpod_gpu',execution_available:false,paid_fallback_allowed:false},next_allowed_actions:[]};
    const source = args.registration_id ? await getOwnedTrainingSource(env.DB,owner,args.registration_id)
      : await findOwnedTrainingSource(env.DB,owner,args);
    const preview=await inspectOwnerRunpodSource(source,args,getSourceToken);
    if (probeRunpodAccess) await addOwnerRunpodAccessEvidence(env,preview);
    const draft=buildOwnerRunpodDraft(env,preview);
    if (draft) {
      // Preview never saves or authorizes a balance-funded plan. Discover
      // the opt-in amount only after all of the current source pins match.
      let option;
      try {
        const amount=JSON.parse(env.OWNER_RUNPOD_COST_EVIDENCE).balance_microusd;
        const candidate=buildOwnerRunpodDraft(env,preview,Math.floor(Date.now()/1000),amount);
        if (prepaidPlan(candidate)) option=candidate;
      } catch { /* Missing operator evidence leaves only the ordinary estimate. */ }
      if (option) Object.assign(preview.machine_state,{prepaid_option:{
        runpod_prepaid_exposure_microusd:option.funding.maximum_prepaid_exposure_microusd,
        evidence_expires_at:option.funding.expires_at,requires_explicit_opt_in:true,
        requires_exact_paid_approval:true,provider_charge_hard_capped:false,
        additional_charge_cap_microusd:0,automatic_retries:'provider_managed'}});
      else if (!draft.provider_charge_hard_capped) Object.assign(preview.machine_state,unverifiedRunpodCost());
      const total=draft.estimated_total_compute_microusd;
      const usd=n=>'$'+(n/1e6).toFixed(6);
      const transfer=runpodDependencyTransfer(draft,preview.machine_state.dependency_transfer?.public_metadata);
      preview.machine_state.dependency_transfer=transfer;
      preview.human_summary+=describeRunpodTransfer(transfer);
      preview.machine_state.compute_budget={
        requested_ceiling_microusd:draft.max_cost_microusd,
        estimated_provider_cost_microusd:draft.estimated_provider_cost_microusd,
        estimated_staging_cost_microusd:draft.estimated_staging_cost_microusd,
        estimated_total_compute_microusd:total,
        estimated_headroom_microusd:total===null ? null : draft.max_cost_microusd-total,
        provider_charge_hard_capped:draft.provider_charge_hard_capped,
        ...(option ? {maximum_prepaid_exposure_microusd:option.funding.maximum_prepaid_exposure_microusd} :
          !draft.provider_charge_hard_capped ? {execution_blocker:'RUNPOD_COST_BOUND_UNVERIFIED'} :
          {maximum_total_microusd:draft.funding.maximum_total_microusd}),
        control_function_cost_included:draft.provider_charge_hard_capped,
        automatic_submission_allowed:false,
      };
      preview.human_summary+=total===null
        ? ' CPU準備費用が不明のため、合計費用を算出できません。'
        : ` GPU等の見積もりは${usd(draft.estimated_provider_cost_microusd)}、CPU準備は${usd(draft.estimated_staging_cost_microusd)}、合計は${usd(total)}です。${option?'計算の予約枠':'指定上限'}は${usd(draft.max_cost_microusd)}です。` +
          (draft.provider_charge_hard_capped ? ` 制御処理を含む確認済み上限は${usd(draft.funding.maximum_total_microusd)}です。` : '制御関数の費用は別途で、請求上限は保証されません。');
      preview.machine_state.plan_prepare_available=true;
      preview.machine_state.prepare_effect=option?'prepaid_opt_in_or_estimate':draft.provider_charge_hard_capped?'save_plan':'save_estimate_only';
      preview.next_allowed_actions=['training_prepare'];
      preview.human_summary+=option ? prepaidNotice(option)+
        ' 残高の利用が明示的に許可された場合だけ、この金額を指定して計画を準備できます。準備後に対象の有料計画を個別に確認してください。' : draft.provider_charge_hard_capped
        ? ' 固定条件の計画を保存できます。有料実行には計画ごとの承認が必要です。'
        : ' '+RUNPOD_ESTIMATE_NOTICE;
    }
    return preview;
  }
  if (args.provider === "kaggle" || args.provider === "huggingface_space") {
    if (env.DB && typeof env.DB.prepare === "function") {
      const source = args.registration_id
        ? await getOwnedTrainingSource(env.DB, owner, args.registration_id)
        : await findOwnedTrainingSource(env.DB, owner, args);
      const preview = await inspectOwnerFreePlan(source, args, getSourceToken);
      if (args.provider === 'huggingface_space' && args.source_run_id !== undefined && preview.machine_state?.candidate_plan) {
        const checkpoint = await resolveOwnerEvaluationCheckpoint(env.DB, owner, args.source_run_id,
          {allowKaggleEarlyRead:env.OWNER_KAGGLE_OUTPUT_READ_ENABLED === 'true',
           allowVerifiedExport:env.OWNER_KAGGLE_EXPORT_READ_ENABLED === 'true'});
        preview.machine_state.candidate_plan.checkpoint_source = checkpoint.reference;
        preview.machine_state.candidate_plan.checkpoint_source_cleanup = checkpoint.cleanup_state;
      }
      // Preview can be blocked for execution while an exact plan can still be
      // prepared. Tell agents about that read/prepare step without claiming
      // that provider quota, admission or the execution route is available.
      if (preview.blocking_reason === 'OWNER_SELECTED_PROVIDER_NOT_READY' && preview.machine_state?.candidate_plan) {
        const preparable = args.provider === 'huggingface_space' ||
          Boolean(await buildOwnerKagglePlan(env, preview, Math.floor(Date.now() / 1000)));
        if (preparable) {
          preview.machine_state.plan_prepare_available = true;
          preview.next_allowed_actions = ['training_prepare'];
          preview.human_summary += ' 実行せずに正確な計画を準備できます。';
        }
      }
      return preview;
    }
    return { schema_version: 2, status: "blocked", blocking_reason: "OWNER_SELECTED_PROVIDER_NOT_READY",
      human_summary: "指定された無料プロバイダーでは、所有者の任意リポジトリ実行はまだ利用できません。有料プロバイダーには切り替えていません。",
      machine_state: { provider: args.provider, paid_fallback_allowed: false }, next_allowed_actions: [] };
  }
  const ownerConfig = ownerTrainingExecutionConfig(env);
  const mapConfig = mapTrainingConfiguration(env);
  const source = args.registration_id
    ? await getOwnedTrainingSource(env.DB, owner, args.registration_id)
    : await findOwnedTrainingSource(env.DB, owner, args);
  // Keep the simple chat path simple: a registered source can be previewed
  // and prepared with only its registration ID. MAP keeps its reviewed fixed
  // bounds; an owner-selected source defaults to a short run and the
  // independently configured per-run ceiling. The caller may narrow either.
  if (source.execution_kind === "map_training") {
    args = { ...args,
      runtime_seconds: args.runtime_seconds ?? MAP_TRAINING_MAX_RUNTIME_SECONDS,
      max_cost_microusd: args.max_cost_microusd ?? MAP_TRAINING_MAX_COST_MICROUSD };
  } else {
    const configuredRuntime = ownerConfig.max_runtime_seconds;
    const configuredCost = ownerConfig.max_cost_microusd;
    args = { ...args,
      runtime_seconds: args.runtime_seconds ?? Math.min(Number.isSafeInteger(configuredRuntime) ? configuredRuntime : 300, 300),
      max_cost_microusd: args.max_cost_microusd ?? Math.min(Number.isSafeInteger(configuredCost)
        ? configuredCost : OWNER_TRAINING_MAX_COST_MICROUSD, OWNER_TRAINING_MAX_COST_MICROUSD) };
  }
  const budgetPolicy = await readProviderBudgetPolicy(env.DB);
  const laneMonthlyLimit = source.execution_kind === "map_training"
    ? mapConfig.monthly_microusd
    : ownerConfig.monthly_microusd;
  const laneMonthlyMaximum = source.execution_kind === "map_training"
    ? MAP_TRAINING_MAX_MONTHLY_MICROUSD : OWNER_TRAINING_MAX_MONTHLY_MICROUSD;
  const budgetAssessment = assessModalTrainingBudget(budgetPolicy, { maxCostMicrousd: args.max_cost_microusd,
    monthlyLimitMicrousd: laneMonthlyLimit, monthlyMaximumMicrousd: laneMonthlyMaximum, requireRemaining: true });
  const modalBudget = budgetAssessment.providerBudget;
  if (!budgetAssessment.policyAvailable) return { schema_version: 2, status: "blocked",
    human_summary: "Modal計算ルート共通の予算ポリシーを確認できないため、計画を作成できません。",
    machine_state: { repository: source.repository, commit: source.commit,
      provider_budget_policy_state: "unavailable" },
    next_allowed_actions: ["experiment_capabilities"], blocking_reason: "PROVIDER_BUDGET_POLICY_UNAVAILABLE" };
  if (!budgetAssessment.limitsSatisfied) return { schema_version: 2, status: "blocked",
    human_summary: "指定された実験上限がModal計算ルート共通の1回または月次上限を超えています。",
    machine_state: { provider: "modal", per_run_limit_usd: modalBudget.per_run_limit_usd,
      monthly_limit_usd: modalBudget.monthly_limit_usd },
    next_allowed_actions: [], blocking_reason: "TRAINING_BUDGET_EXCEEDS_MODAL_PROVIDER_POLICY" };
  if (source.execution_kind === "map_training") return previewMapTrainingPlan(env, owner, args, source);
  return previewModalOwnerTrainingPlan(env, args, source, getSourceToken);
}

