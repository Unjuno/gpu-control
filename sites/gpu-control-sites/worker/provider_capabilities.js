import {ownerRunpodPipelineConfigured, runpodStorageReadiness} from "./owner_runpod_admission.js";
import {unverifiedRunpodCost} from "./owner_runpod_estimate.js";
import { newHfRequestHint } from './owner_hf_submit_preflight.js';
import { hfReceiverConfigured } from './owner_hf_submit.js';
import { ownerKaggleDatasetLimit } from "./training_policy.js";
import { ownerKaggleAdmissionConfigured } from "./owner_kaggle_admission.js";
import {pendingKaggleSend,independentKaggleHint} from './kaggle_isolation.js';
import { readProviderBudgetPolicy } from "./provider_budget_policy.js";
import { runpodConfigured } from "./runpod_provider.js";
import { RUNPOD_WORKLOAD } from "./runpod_plan.js";
import { WORKLOADS } from "./workload_registry.js";
import { PROVIDERS, PROVIDER_ROUTES } from "./provider_catalog.js";
import { MODAL_MAX_RUNTIME_SECONDS, MODAL_PRICING_CHECKED_AT, MODAL_PRICING_SOURCE,
  MODAL_SANDBOX_COST_CEILING_USD, MODAL_SANDBOX_RESOURCES, estimateModalSandboxCostUsd } from "./modal_cpu_policy.js";
import { getOwnerTrainingCapability } from "./owner_training_capabilities.js";
import { runpodAdmissionBlocker } from "./runpod_admission.js";
import { readRunpodConfiguration } from "./runpod_configuration.js";
import { modalCpuAdmissionEnabled } from "./modal_cpu_policy.js";
import { modalGpuWorkloadAdmissionEnabled } from "./modal_gpu_policy.js";
import { isMcpOwnerAllowed, mcpOwnerAllowlistStatus } from "./mcp_request_auth.js";

const WORKLOAD = WORKLOADS.tiny_stories.id;
const KAGGLE_WORKLOAD = WORKLOADS.kaggle_training.id;
const ZERO_GPU_WORKLOAD = WORKLOADS.huggingface_evaluation.id;
const MODAL_GPU_WORKLOAD = WORKLOADS.modal_gpu_canary.id;

function providerRouteCapability(route) {
  const provider = PROVIDERS[route.provider];
  const free = provider.billing_model === "included_quota" && provider.subscription_cost_outside_gpu_control !== true;
  const paid = provider.billing_model === "usage_billed";
  return {
    id: route.id,
    enabled: false,
    configured: false,
    free,
    paid,
    billing_model: provider.billing_model,
    ...(provider.quota_balance_available_via_api === false ? { quota_limited: true,
      exact_run_cost_available: false, subscription_cost_outside_gpu_control: true } : {}),
    credit_eligible: provider.credit_eligible,
    ...(route.gpu_count ? { gpu_count: route.gpu_count } : {}),
    ...(route.api_version ? { api_version: route.api_version } : {}),
    ...(route.execution_interface ? { execution_interface: route.execution_interface } : {}),
    ...(provider.paid_fallback_allowed === false ? { paid_fallback_allowed: false } : {}),
  };
}

async function humanAuthorizationStoreReady(env) {
  try {
    const row = await env.DB.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name='human_authorizations'").first();
    return row?.name === "human_authorizations";
  } catch {
    return false;
  }
}

function workloadCapabilityEntries(env, enabledByWorkloadId) {
  const byId = new Map(Object.values(WORKLOADS).map((workload) => [workload.id, workload]));
  // Keep the established response order stable; newly registered workloads
  // remain visible, but are appended and disabled until explicitly supported.
  const workloads = [...byId.values()].sort((left, right) =>
    (left.capability_order ?? Number.MAX_SAFE_INTEGER) -
    (right.capability_order ?? Number.MAX_SAFE_INTEGER));
  return workloads.map((workload) => {
    const capability = {
      id: workload.id,
      name: workload.display_name,
      providers: [workload.provider],
      enabled: enabledByWorkloadId.get(workload.id) === true,
      provider: workload.provider,
      requires_gpu: workload.requires_gpu,
      max_runtime_seconds: workload.runtime_seconds,
      max_cost_usd: workload.cost_ceiling_usd,
      cancellation: workload.cancellation,
    };
    if (workload.id === WORKLOAD) {
      capability.sandbox_resources = { ...MODAL_SANDBOX_RESOURCES };
      capability.estimated_max_sandbox_cost_usd = estimateModalSandboxCostUsd(workload.runtime_seconds);
      capability.image_digest = env.CPU_WORKLOAD_IMAGE_DIGEST || null;
    } else if (workload.id === RUNPOD_WORKLOAD) {
      capability.image = readRunpodConfiguration(env)?.image ?? null;
    } else if (workload.id === MODAL_GPU_WORKLOAD) {
      capability.gpu = workload.adapter_manifest.gpu;
    } else if ([KAGGLE_WORKLOAD, ZERO_GPU_WORKLOAD].includes(workload.id)) {
      capability.paid_fallback_allowed = false;
    }
    return capability;
  });
}

export async function getExperimentCapabilities(env, owner, { modalConfigured }) {
  if (!env.DB) return { available: false, blocker: "D1_NOT_CONFIGURED", providers: [], workloads: [] };
  const budgetPolicy = await readProviderBudgetPolicy(env.DB);
  const providerBudgets = budgetPolicy.provider_budgets;
  const modalProviderBudget = providerBudgets.find((item) => item.provider === PROVIDERS.modal.budget_provider);
  const providerBudgetPolicyReady = budgetPolicy.state === "ready";
  const authorizationStoreReady = await humanAuthorizationStoreReady(env);
  const providerConfigured = modalConfigured(env);
  const runpodProviderConfigured = runpodConfigured(env);
  const runpodBlocker = runpodAdmissionBlocker(env);
  const runpodCompletionTransportVerified = runpodBlocker !== "RUNPOD_LIVE_COMPLETION_TRANSPORT_UNVERIFIED";
  const runpodEnabled = runpodBlocker === null && runpodProviderConfigured && authorizationStoreReady && providerBudgetPolicyReady;
  // Capabilities is read-only. Defer the billable live health probe until submit,
  // after the exact plan's one-use human authorization has been verified.
  const modalCpuBudgetAvailable = Number.isSafeInteger(modalProviderBudget?.monthly_remaining_microusd) &&
    modalProviderBudget.monthly_remaining_microusd >= 10_000;
  const available = modalCpuAdmissionEnabled(env) && providerConfigured && authorizationStoreReady &&
    providerBudgetPolicyReady && modalCpuBudgetAvailable;
  const providers = Object.values(PROVIDER_ROUTES).map(providerRouteCapability);
  const providerByRoute = new Map(providers.map((provider) => [provider.id, provider]));
  Object.assign(providerByRoute.get(PROVIDER_ROUTES.modal_cpu.id), { enabled: available, configured: providerConfigured });
  Object.assign(providerByRoute.get(PROVIDER_ROUTES.modal_gpu.id), {
    blocker: "PROVIDER_ADAPTER_NOT_CONFIGURED",
    budget_scope: modalProviderBudget?.scope ?? null,
    monthly_limit_usd: modalProviderBudget?.monthly_limit_usd ?? null,
    per_run_limit_usd: modalProviderBudget?.per_run_limit_usd ?? null,
  });
  Object.assign(providerByRoute.get(PROVIDER_ROUTES.runpod_gpu.id), {
    enabled: runpodEnabled,
    configured: runpodProviderConfigured,
    completion_transport_verified: runpodCompletionTransportVerified,
    blocker: runpodEnabled ? null : (!providerBudgetPolicyReady ? "PROVIDER_BUDGET_POLICY_UNAVAILABLE" :
      !runpodProviderConfigured ? "RUNPOD_PROVIDER_NOT_CONFIGURED" :
      runpodBlocker ?? "RUNPOD_WORKLOAD_ADMISSION_DISABLED"),
  });
  for (const routeId of [PROVIDER_ROUTES.kaggle.id, PROVIDER_ROUTES.huggingface_space.id]) {
    Object.assign(providerByRoute.get(routeId), { blocker: "PROVIDER_ADAPTER_NOT_CONFIGURED" });
  }
  // Never infer a repository execution grant from the registered canary.
  const catalogDraft = env.OWNER_RUNPOD_CATALOG_DRAFT_ENABLED === 'true';
  const pipelineConfigured=ownerRunpodPipelineConfigured(env);
  const storage=(catalogDraft || pipelineConfigured) ? await runpodStorageReadiness(env.DB) : null;
  const runpodPreflight = !catalogDraft && pipelineConfigured && storage?.standard===true;
  providerByRoute.get(PROVIDER_ROUTES.runpod_gpu.id).owner_selected_repository = {
    execution_available: runpodPreflight ? null : false,
    submission_preflight_configured: runpodPreflight,
    catalog_draft_only: catalogDraft,
    standalone_tensor_evaluation: {entrypoint_suffix:'_tensor.py',runtime:'restricted_tensor_client',
      required_operation:'matrix_multiply',outputs:['metrics.json'],direct_cuda:false},
    native_cuda_isolation_verified:false,
    ...(storage ? {input_ledger_ready:storage.standard,large_input_ledger_ready:storage.large} : {}),
    ...(catalogDraft ? unverifiedRunpodCost() : {}),
    blocking_reason: runpodPreflight ? null : catalogDraft ? 'OWNER_RUNPOD_CATALOG_DRAFT_ONLY' :
      pipelineConfigured ? 'OWNER_RUNPOD_SCHEMA_NOT_READY' : 'OWNER_RUNPOD_ADAPTER_NOT_READY',
    exact_paid_plan_approval_required: true, provider_charge_hard_capped: false,
    paid_fallback_allowed: false, staging_may_incur_charges: true,
    next_actions: ['training_preview'],
  };
  providerByRoute.get(PROVIDER_ROUTES.kaggle.id).owner_selected_repository = {
    // Configuration permits preflight, but does not prove quota, source,
    // adapter readiness, cost, or that a specific plan can execute.
    execution_available: ownerKaggleAdmissionConfigured(env) ? null : false,
    submission_preflight_configured: ownerKaggleAdmissionConfigured(env),
    dataset_limit: ownerKaggleDatasetLimit(), staging_may_incur_charges: true,
  };
  const pending = await pendingKaggleSend(env,owner);
  const separate=await independentKaggleHint(env,owner,pending);
  const kaggleRoute=providerByRoute.get(PROVIDER_ROUTES.kaggle.id).owner_selected_repository;
  if (separate && kaggleRoute.submission_preflight_configured) Object.assign(kaggleRoute,{
    execution_available:null,independent_evaluation_only:separate,protected_run:pending.details,
    owner_action:separate.mode==='verified_continuation'
      ? '以前の送信は保留中です。本人が依頼した別の評価を1件ずつ計画できます。追加パッケージなし、120秒、無料GPUに限定し、以前の送信は再実行しません。'
      : '以前の送信は保留中です。明示的に依頼された別ファイル1件だけ計画できます。既存の送信は再実行しません。',
    next_actions:['training_list','training_prepare'],
  });
  else if (pending) Object.assign(kaggleRoute,
    {execution_available:false,blocking_reason:pending.reason,owner_action:pending.summary,
      ...pending.details, next_actions:['training_list']});
  // The registered Orbitune evaluator and an arbitrary owner repository are
  // different execution contracts. Provider enabled must not imply the latter.
  const hfPreflight=hfReceiverConfigured(env);
  providerByRoute.get(PROVIDER_ROUTES.huggingface_space.id).owner_selected_repository = {
    execution_available: hfPreflight?null:false, allowed_task: 'evaluate', max_runtime_seconds: 60,
    submission_preflight_configured:hfPreflight, runtime:'restricted_tensor_client',
    ...(env.OWNER_HF_ADAPTER_COMMIT ? {current_included_credit_evidence_required:true,
      operator_window:{task:'evaluate',extra_wheels:false,outputs:['metrics.json'],max_validity_seconds:3600,
        remaining_capacity:'checked_at_submit',owner_confirmation_required:true}} : {}),
    checkpoint_input_supported:false, next_actions:['training_preview'],
    isolation_verified: false, source_transport_verified: false, quota_verified: false,
    result_recovery_verified: false, paid_fallback_allowed: false,
    blocking_reason: hfPreflight?null:'OWNER_SELECTED_PROVIDER_NOT_READY',
  };
  const enabledByWorkloadId = new Map([
    [WORKLOAD, available],
    [RUNPOD_WORKLOAD, runpodEnabled],
  ]);
  const result = {
    schema_version: 2,
    status: "ok",
    human_summary: available
      ? "Capabilitiesを確認しました。Modal CPUは1 core / 512 MiB、最大30秒です。実際の接続確認はplan確認後に行います。Sandbox使用料は利用可能なクレジットがあれば充当されます。"
      : "Capabilitiesを確認しました。Modal CPU routeは停止中です。他provider/workloadの可否は各enabledとblockerを参照してください。",
    machine_state: { available, provider_configured: providerConfigured, provider_ready: null, provider_health_checks: { configured: providerConfigured, deferred_until_authorized_submit: true }, human_authorization_store_ready: authorizationStoreReady, explicit_plan_confirmation_required: true, owner_access: { ...mcpOwnerAllowlistStatus(env), current_owner_authorized: isMcpOwnerAllowed(owner, env) }, admission_enabled: modalCpuAdmissionEnabled(env), provider: PROVIDER_ROUTES.modal_cpu.id, workload: WORKLOAD, free: false, paid: true, credit_eligible: true, max_runtime_seconds: MODAL_MAX_RUNTIME_SECONDS, max_inflight: 1, sandbox_resources: { ...MODAL_SANDBOX_RESOURCES }, estimated_max_sandbox_cost_usd: estimateModalSandboxCostUsd(MODAL_MAX_RUNTIME_SECONDS), max_sandbox_cost_ceiling_usd: MODAL_SANDBOX_COST_CEILING_USD, control_function_cost_included: false, price_source: MODAL_PRICING_SOURCE, price_checked_at: MODAL_PRICING_CHECKED_AT, image_fingerprint: env.MODAL_WORKLOAD_IMAGE_FINGERPRINT || null },
    blocking_reason: available ? null : (!providerBudgetPolicyReady ? "PROVIDER_BUDGET_POLICY_UNAVAILABLE" :
      !modalCpuBudgetAvailable ? "PROVIDER_BUDGET_EXHAUSTED" :
      !authorizationStoreReady ? "HUMAN_AUTHORIZATION_STORAGE_NOT_CONFIGURED" :
      !providerConfigured ? "MODAL_PROVIDER_NOT_CONFIGURED" : "CPU_WORKLOAD_ADMISSION_DISABLED"),
    providers,
    workloads: workloadCapabilityEntries(env, enabledByWorkloadId),
    provider_budget_policy_state: budgetPolicy.state,
    provider_budgets: providerBudgets,
    paid_execution: "parked",
  };
  const ownerTraining = await getOwnerTrainingCapability(env, owner, budgetPolicy);
  result.machine_state.owner_selected_training = ownerTraining.capability;
  for (const id of [PROVIDER_ROUTES.kaggle.id, PROVIDER_ROUTES.runpod_gpu.id]) {
    const source = providerByRoute.get(id).owner_selected_repository;
    source.stage_image_matches = ownerTraining.stage_matches?.[id] ?? null;
    source.evaluation_entrypoint = 'relative_python_file';
    if (source.stage_image_matches === false) {
      source.execution_available = false;
      source.submission_preflight_configured = false;
      // Prior uncertain sends and unpaid drafts take precedence over build drift.
      if (!source.blocking_reason) Object.assign(source, {
        blocking_reason:'OWNER_STAGE_IMAGE_MISMATCH',next_actions:['training_list'],
        owner_action:'準備環境のバージョンが一致しません。管理者による更新が必要です。新しい計画や再送は不要です。',
      });
    }
  }
  const hfSource = providerByRoute.get(PROVIDER_ROUTES.huggingface_space.id).owner_selected_repository;
  if (hfPreflight && hfSource.operator_window) {
    // A hint for a new request only. It cannot release a job, spend an
    // approval or invalidate earlier receipts or explicit per-run evidence.
    const state = ownerTraining.hf_coverage ?? 'unknown';
    const needsReview = ['review_required','exhausted','hour_ending'].includes(state);
    hfSource.operator_window.remaining_capacity = state;
    hfSource.evaluation_entrypoint = 'relative_python_file';
    hfSource.next_actions = needsReview ? ['training_list'] : ['training_prepare'];
    // The current interactive review can be narrower than the general
    // contract. Keep the first limit clients read in sync with that review.
    // A preflight blocker below takes priority over any planning guidance.
    if (state === 'live_checks_required') {
      hfSource.max_runtime_seconds = 30;
      hfSource.operator_window.max_runtime_seconds = hfSource.max_runtime_seconds;
      hfSource.owner_action = '本人のリポジトリから実行する無料評価は最大30秒です。追加パッケージなしでtensor_clientを使い、送信時に無料枠を再確認します。';
    }
    if (state === 'live_checks_required' || state === 'window_checked_at_submit')
      Object.assign(hfSource,await newHfRequestHint(env.DB,Math.floor(Date.now()/1000)));
    if (needsReview) {
      hfSource.execution_available = false;
      hfSource.blocking_reason = state === 'exhausted' ? 'HF_COVERAGE_EXHAUSTED' :
        state === 'hour_ending' ? 'HF_COVERAGE_HOUR_ENDING' : 'HF_COVERAGE_REVIEW_REQUIRED';
      hfSource.owner_action = state === 'exhausted' ?
        '新規評価用の準備・通信枠を使用済みです。別の計画を作り直さず、利用枠の再確認を待ってください。' :
        state === 'hour_ending' ? '現在の確認時間が終了します。次のUTC正時以降に利用条件を確認してください。' :
        '新規評価には運用側で付与枠と自動課金設定の確認が必要です。キーの再発行や再送は不要です。';
    }
  }
  if (!ownerTraining.adapter_configured) {
    result.provider_adapter = { configured: false, available: false, blocker: "PROVIDER_ADAPTER_NOT_CONFIGURED" };
    return result;
  }
  if (!ownerTraining.adapter_available) {
    result.provider_adapter = { configured: true, available: false, blocker: "PROVIDER_ADAPTER_UNAVAILABLE" };
    return result;
  }
  result.provider_adapter = { configured: true, available: true,
    capabilities: ownerTraining.adapter_capabilities };
  const adapterWorkloads = new Map(Object.values(WORKLOADS)
    .filter((workload) => workload.adapter_manifest && PROVIDER_ROUTES[workload.provider]?.adapter_hosted)
    .map((workload) => [workload.provider, workload.id]));
  try {
    for (const [providerId, workloadId] of adapterWorkloads) {
      const adapterProvider = ownerTraining.adapter_providers.find((item) => item?.id === providerId);
      const provider = result.providers.find((item) => item.id === providerId);
      const modalGpuRoute = providerId === PROVIDER_ROUTES.modal_gpu.id;
      const budgetProviderId = PROVIDERS[PROVIDER_ROUTES[providerId].provider].budget_provider;
      const budgetProvider = modalGpuRoute ? modalProviderBudget
        : providerBudgets.find((item) => item.provider === budgetProviderId);
      provider.configured = adapterProvider?.configured === true;
      provider.enabled = providerBudgetPolicyReady && provider.configured && adapterProvider?.paid_fallback === false &&
        (!modalGpuRoute || Number.isSafeInteger(budgetProvider?.monthly_remaining_microusd) &&
          budgetProvider.monthly_remaining_microusd >= 10_000 && modalGpuWorkloadAdmissionEnabled(env) &&
          budgetProvider?.modal_gpu_admission_enabled === true);
      if (modalGpuRoute && budgetProvider) {
        provider.budget_scope = budgetProvider.scope;
        provider.monthly_limit_usd = budgetProvider.monthly_limit_usd;
        provider.per_run_limit_usd = budgetProvider.per_run_limit_usd;
      }
      provider.blocker = provider.enabled ? null : (!providerBudgetPolicyReady ? "PROVIDER_BUDGET_POLICY_UNAVAILABLE" : modalGpuRoute
        ? (!provider.configured ? "MODAL_GPU_PROVIDER_NOT_CONFIGURED"
          : (budgetProvider?.monthly_remaining_microusd ?? 0) < 10_000 ? "PROVIDER_BUDGET_EXHAUSTED"
            : "MODAL_GPU_WORKLOAD_ADMISSION_DISABLED")
        : "FREE_PROVIDER_NOT_CONFIGURED");
      const workload = result.workloads.find((item) => item.id === workloadId);
      if (workload) workload.enabled = provider.enabled;
    }
  } catch {
    result.provider_adapter = { configured: true, available: false, blocker: "PROVIDER_ADAPTER_UNAVAILABLE" };
    ownerTraining.capability.blocker = "OWNER_TRAINING_ADAPTER_READINESS_UNAVAILABLE";
  }
  return result;
}

