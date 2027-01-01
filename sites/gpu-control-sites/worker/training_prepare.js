import {kaggleMachine} from './kaggle_progress.js';
import {prepaidNotice,prepaidPlan,validPrepaidInput} from './owner_runpod_prepaid.js';
import {runpodDispatchInventoryClear,runpodCapacityWait} from './owner_runpod_workers.js';
import {kagglePlanGate} from './kaggle_isolation.js';
import {HF_EVALUATOR_DIGEST,hfPreflightConfigured} from './owner_hf_submit.js';
import {hfControlTerms} from './owner_hf_funding.js';
import {hfPreflightBlocker} from './owner_hf_submit_preflight.js';
import { getTrainingAuthorization, supportsMcpTrainingSubmit, trainingAuthorizationUrl } from "./training_authorization.js";
import { assessModalTrainingBudget, readProviderBudgetPolicy } from "./provider_budget_policy.js";
import { MAP_TRAINING_MAX_MONTHLY_MICROUSD, OWNER_TRAINING_MAX_MONTHLY_MICROUSD, ownerKaggleDatasetLimit } from "./training_policy.js";
import { ownerTrainingAdmissionEnabled, ownerTrainingExecutionConfig } from "./training_runtime_profile.js";
import { mapTrainingConfiguration } from "./map_training_configuration.js";
import { previewTrainingPlan } from "./training_preview.js";
import { sha256Hex } from "./sha256.js";
import { buildOwnerKagglePlan } from "./owner_kaggle_plan.js";
import { getOwnedTrainingSource, planDeadlineJst } from "./training_source.js";
import { ownerKaggleAdmissionConfigured, ownerKaggleLargeInputConfigured } from "./owner_kaggle_admission.js";
import { buildOwnerRunpodDraft, matchesRunpodRelease, OWNER_RUNPOD_PREPARATION_SECONDS } from "./owner_runpod_plan.js";
import {ownerRunpodPipelineConfigured, runpodStorageReady} from "./owner_runpod_admission.js";
import {RUNPOD_ESTIMATE_NOTICE, unverifiedRunpodCost, runpodDependencyTransfer, describeRunpodTransfer} from './owner_runpod_estimate.js';

import { trainingControlPlaneSha } from './training_security_configuration.js';

// The authorization schema uses image_digest for runtime identity. Pin the
// evaluator files separately from the private Space revision and host image.

/** Persist the exact preview plan under the owner's idempotency key. */
export async function prepareTrainingPlan(env, owner, args, getSourceToken = async () => null, isConfigured = () => true) {
  const mapConfig = mapTrainingConfiguration(env);
  const { idempotency_key: key, expected_space_revision: requestedRevision, runpod_prepaid_exposure_microusd: exposure, ...inputs } = args;
  if (!validPrepaidInput(inputs,exposure))
    throw new Error('INVALID_ARGUMENTS');
  const configuredRevision = inputs.provider==='huggingface_space' ? env.OWNER_HF_EXPECTED_SPACE_REVISION : undefined;
  if (configuredRevision!==undefined && (typeof configuredRevision!=='string' ||
      !/^[a-f0-9]{40}$/.test(configuredRevision) ||
      requestedRevision!==undefined && requestedRevision!==configuredRevision)) {
    return {schema_version:2,status:'blocked',blocking_reason:'HF_SPACE_REVISION_MISMATCH',
      human_summary:'サーバーに固定した評価先と一致しないため計画を保存していません。実行は開始していません。',
      machine_state:{provider:'huggingface_space',execution_available:false},next_allowed_actions:['training_preview']};
  }
  const revision=requestedRevision===undefined ? configuredRevision : requestedRevision;
  if (revision !== undefined && (inputs.provider !== 'huggingface_space' ||
      typeof revision !== 'string' || !/^[a-f0-9]{40}$/.test(revision))) throw new Error('INVALID_ARGUMENTS');
  let preview = await previewTrainingPlan(env, owner, inputs, getSourceToken);
  // Keep display-only estimates out of the exact plan and its fingerprint.
  const wheelMetadata=preview.machine_state?.dependency_transfer?.public_metadata;
  const runpodWait=inputs.provider==='runpod_gpu' && preview.machine_state?.pool_observation?.endpoint_configuration==='matched' &&
    preview.machine_state.owner_endpoint_access==='verified' && runpodCapacityWait(preview.machine_state.owner_endpoint_queue);
  const endpointReady = preview.machine_state?.pool_observation?.endpoint_configuration === 'matched' &&
    preview.machine_state?.owner_endpoint_access === 'verified' && runpodDispatchInventoryClear(preview.machine_state.owner_endpoint_queue);
  const initializationAssumed = preview.machine_state?.pool_observation?.initialization_assumption_only === true;
  if (inputs.provider==='runpod_gpu' && preview.blocking_reason==='OWNER_RUNPOD_ADAPTER_NOT_READY' &&
      preview.machine_state?.registration_id) {
    const source=await getOwnedTrainingSource(env.DB,owner,preview.machine_state.registration_id);
    const matches=source.repository===preview.machine_state.repository && source.commit===preview.machine_state.commit;
    const draft=matches ? buildOwnerRunpodDraft(env,preview,Math.floor(Date.now()/1000),exposure) : null;
    if (draft) preview={...preview,status:'ok',blocking_reason:null,machine_state:draft};
  }
  if (inputs.provider === 'kaggle' && preview.blocking_reason === 'OWNER_SELECTED_PROVIDER_NOT_READY' &&
      preview.machine_state?.registration_id) {
    const source = await getOwnedTrainingSource(env.DB, owner, preview.machine_state.registration_id);
    // An explicitly selected free-provider plan still requires scoped access
    // and a validated manifest, even for a legacy registration.
    const matchesSource = preview.machine_state.repository === source.repository &&
      preview.machine_state.commit === source.commit;
    const draft = matchesSource
      ? await buildOwnerKagglePlan(env, preview, Math.floor(Date.now() / 1000)) : null;
    if (draft) preview = { ...preview, status: 'ok', blocking_reason: null, machine_state: draft };
  }
  if (inputs.provider === 'huggingface_space' && preview.blocking_reason === 'OWNER_SELECTED_PROVIDER_NOT_READY' &&
      preview.machine_state?.registration_id && preview.machine_state?.candidate_plan) {
    const source = await getOwnedTrainingSource(env.DB, owner, preview.machine_state.registration_id);
    const candidate = preview.machine_state.candidate_plan;
    const manifest = preview.machine_state.manifest;
    if (manifest?.task === 'evaluate' &&
        candidate.task === 'evaluate' && candidate.repository === source.repository && candidate.commit === source.commit &&
        candidate.paid_fallback_allowed === false && candidate.requested_gpu_cost_ceiling_microusd === 0 &&
        candidate.entrypoint === manifest.entrypoint && candidate.dependencies_lock === manifest.dependencies_lock &&
        candidate.manifest_sha256 === preview.machine_state.manifest_sha256 &&
        candidate.lock_sha256 === preview.machine_state.dependency_lock?.sha256 &&
        Number.isSafeInteger(candidate.runtime_seconds) && candidate.runtime_seconds >= 1 && candidate.runtime_seconds <= 60) {
      const plan = { execution_kind: 'owner_selected_python', provider: 'huggingface_space',
        registration_id: source.registration_id, execution_spec_id: candidate.execution_spec_id,
        repository: source.repository, commit: source.commit, manifest,
        ...(candidate.experiment_overlay ? {experiment_overlay:candidate.experiment_overlay} : {}),
        manifest_sha256: candidate.manifest_sha256, lock_sha256: candidate.lock_sha256,
        dependencies_lock: candidate.dependencies_lock, command: ['python', candidate.entrypoint, ...(manifest.arguments || [])],
        ...(revision ? {expected_space_revision:revision} : {}),
        ...(revision && typeof trainingControlPlaneSha(env)==='string' &&
          /^[a-f0-9]{40}$/.test(trainingControlPlaneSha(env)) ? {
            control_plane_sha:trainingControlPlaneSha(env),
            image_digest:HF_EVALUATOR_DIGEST,
            provider_resource_id:'gpu-control-provider-adapter/owner_hf_evaluation',
            max_cost_microusd:0,
          } : {}),
        accelerator: 'ZeroGPU', gpu_count: 1, runtime_seconds: candidate.runtime_seconds,
        provider_max_cost_microusd: 0, paid_fallback_allowed: false,
        ...hfControlTerms(env), quota_state: 'unverified', isolation_state: 'unverified',
        ...(candidate.checkpoint_source ? { checkpoint_source:candidate.checkpoint_source,
          checkpoint_source_cleanup:candidate.checkpoint_source_cleanup } : {}) };
      preview = { ...preview, status: 'ok', blocking_reason: null, machine_state: plan };
    }
  }
  if (preview.status !== "ok") return preview;

  const { executable, ...plan } = preview.machine_state;
  const json = JSON.stringify(plan);
  if (plan.experiment_overlay && new TextEncoder().encode(json).length > 48 * 1024) return {
    schema_version:2,status:'blocked',human_summary:'実験設定と依存lockの合計が送信上限を超えています。計画は保存していません。',
    machine_state:{repository:plan.repository,commit:plan.commit},next_allowed_actions:[],
    blocking_reason:'TRAINING_EXPERIMENT_PLAN_TOO_LARGE' };
  const fingerprint = await sha256Hex(JSON.stringify([owner, json]));
  const now = Math.floor(Date.now() / 1000);
  // Only the unsent proposal may outlive ten minutes. Authorization is
  // created separately, stays single-use and still expires within 600s.
  // Leave the full CPU staging window before the reviewed balance expires
  // for any extension. Never renew a saved plan on a repeated prepare.
  let expires = plan.provider === 'huggingface_space' ? now + 600 : Math.min(now + 600, plan.quote_expires_at);
  if (prepaidPlan(plan) && matchesRunpodRelease(env,plan,now)) {
    const reviewedUntil=Math.min(plan.funding.expires_at,plan.staging_quote_expires_at,plan.quote_expires_at);
    expires=Math.min(reviewedUntil,now+1800,Math.max(expires,reviewedUntil-OWNER_RUNPOD_PREPARATION_SECONDS));
  }
  if (expires <= now) throw new Error("TRAINING_PLAN_EXPIRED");
  await env.DB.prepare(`INSERT INTO training_plans
    (id, owner_id, registration_id, idempotency_key, fingerprint, plan_json, created_at, expires_at)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(owner_id, idempotency_key) DO NOTHING`)
    .bind(crypto.randomUUID().replaceAll("-", ""), owner, plan.registration_id, key, fingerprint, json, now, expires).run();
  const existing = await env.DB.prepare(`SELECT id, fingerprint, expires_at, cancelled_at, dispatch_claimed_at FROM training_plans
    WHERE owner_id=? AND idempotency_key=?`).bind(owner, key).first();
  if (existing?.fingerprint !== fingerprint) throw new Error("IDEMPOTENCY_KEY_CONFLICT");
  if (existing.expires_at <= now) throw new Error("TRAINING_PLAN_EXPIRED");
  const state = existing.cancelled_at !== null ? "cancelled"
    : existing.dispatch_claimed_at !== null ? "dispatching" : "prepared";
  const authorization = await getTrainingAuthorization(env.DB, owner, existing.id, fingerprint);
  const authorized = state === "prepared" && authorization?.authorized_at !== null &&
    authorization?.authorized_at !== undefined && authorization?.expires_at > now &&
    authorization?.consumed_at === null;
  const mcpSubmitAuthorization = supportsMcpTrainingSubmit(plan);
  const ownerSelected = plan.execution_kind === "owner_selected_python";
  const kaggleDraft = ownerSelected && plan.provider === 'kaggle';
  const hfDraft = ownerSelected && plan.provider === 'huggingface_space';
  const runpodDraft = ownerSelected && plan.provider === 'runpod_gpu';
  const largeKaggleDraft = kaggleDraft && Object.hasOwn(plan, 'dataset_verification_runtime_seconds');
  const ownerConfig = ownerTrainingExecutionConfig(env);
  const fundedRunpod = runpodDraft && matchesRunpodRelease(env,plan,now);
  const admission = kaggleDraft ? ownerKaggleAdmissionConfigured(env) : hfDraft ? hfPreflightConfigured(env,plan,HF_EVALUATOR_DIGEST) : runpodDraft ? fundedRunpod && endpointReady && ownerRunpodPipelineConfigured(env) && await runpodStorageReady(env.DB,plan) : ownerSelected
    ? ownerTrainingAdmissionEnabled(env) &&
      ownerConfig.max_runtime_seconds >= plan.runtime_seconds
    : mapConfig.admission_enabled &&
      mapConfig.runtime_seconds === plan.runtime_seconds;
  const actions = state === "prepared" ? ["training_status", "training_cancel"] : ["training_status"];
  // MCP-confirmable plans are authorized by the exact destructive submit call.
  // The connected host presents its native confirmation once for that run.
  const providerConfigured = isConfigured(env);
  const currentBudgetPolicy = await readProviderBudgetPolicy(env.DB);
  const planMonthlyBudget = plan.monthly_budget_microusd ?? mapConfig.monthly_microusd;
  const runpodPolicy=currentBudgetPolicy?.provider_budgets?.find(item=>item.provider==='runpod_gpu');
  const runpodBudgetReady=runpodDraft && runpodPolicy?.policy_available===true && Number.isSafeInteger(plan.max_cost_microusd) &&
    plan.max_cost_microusd<=runpodPolicy.per_run_limit_microusd && assessModalTrainingBudget(currentBudgetPolicy,
      {maxCostMicrousd:plan.estimated_staging_cost_microusd,monthlyLimitMicrousd:ownerConfig.monthly_microusd,
        requireRemaining:true,requireGpuAdmission:false}).ready;
  const hfBudgetReady=plan.max_cost_microusd===0 && (plan.control_reservation_microusd===undefined ||
    assessModalTrainingBudget(currentBudgetPolicy,{maxCostMicrousd:plan.control_reservation_microusd,
      requireRemaining:true,requireGpuAdmission:false}).ready);
  const gpuBudgetReady = hfDraft ? hfBudgetReady : runpodDraft ? runpodBudgetReady : assessModalTrainingBudget(currentBudgetPolicy, { maxCostMicrousd: plan.max_cost_microusd,
    monthlyLimitMicrousd: planMonthlyBudget, requireRemaining:true, requireGpuAdmission: !kaggleDraft }).ready;
  const preflightLimit=kaggleDraft && state==='prepared' && admission ? (await kagglePlanGate(env,owner,existing.id,fingerprint,plan,now)).blocker
    : hfDraft && state==='prepared' && admission && plan.control_reservation_microusd!==undefined
    ? await hfPreflightBlocker(env.DB,existing.id,now,existing.expires_at)
    : state==='prepared' && fundedRunpod && runpodWait ?
      {...runpodWait,summary:'計画を保存しました。'+runpodWait.summary+'同じ計画の期限と状態を確認してください。'} : null;
  const executableNow = state === "prepared" && !preflightLimit && (!largeKaggleDraft || ownerKaggleLargeInputConfigured(env)) && admission && gpuBudgetReady && providerConfigured &&
    (authorized || mcpSubmitAuthorization);
  if (executableNow) actions.unshift("training_submit");
  if (kaggleDraft && preflightLimit) actions.unshift("training_list");
  const transfer=runpodDraft ? runpodDependencyTransfer(plan,wheelMetadata) : null;
  return { ...preview, approved_plan: plan, next_allowed_actions: actions,
    ...(preflightLimit ? {blocking_reason:preflightLimit.reason,status:'blocked'} : {}),
    human_summary: preflightLimit ? preflightLimit.summary : runpodDraft
      ? 'RunPodの固定commit・GPU・費用条件を計画として保存しました。' + prepaidNotice(plan) + describeRunpodTransfer(transfer) +
        (initializationAssumed ? '初期化時間は未確認で420秒を仮定しています。' : '') +
        (plan.estimated_staging_cost_microusd === null ? 'ソース準備用CPUの料金は未確認です。'
          : `ソース準備用CPUを含む計算費用の見積もりは$${(plan.estimated_total_compute_microusd/1_000_000).toFixed(6)}です。`) +
        (!fundedRunpod ? RUNPOD_ESTIMATE_NOTICE : executableNow
          ? 'この有料計画の個別承認が必要です。送信時に料金と実行環境を再確認します。'
          : '実行環境または予算の条件を満たしていないため、まだ送信できません。')
      : hfDraft
      ? 'ZeroGPUの評価計画を保存しました。' +
        (plan.control_reservation_microusd ? 'GPU費用と追加請求の上限は$0です。送信時にModalの付与枠から準備・通信分$0.10を確保します。' :
          '準備・制御処理の費用は未確認です。一部の契約では無料枠を超えるとプリペイド残高を消費します。$0の計画値はプロバイダー側の課金停止を証明しません。') +
        (plan.checkpoint_source ? '既存checkpointを入力する経路は未対応のため送信できません。' :
          !hfBudgetReady ? '制御処理用の残枠を確認できないため送信できません。' :
          executableNow ? '送信時にこの計画の承認、無料枠、隔離と結果回収を再確認します。有効な運用確認記録がなければGPUは起動しません。' :
          '現時点では実行受付を確認できないため送信できません。無料quota超過後の有料延長は使用しません。')
      : kaggleDraft
      ? `Kaggle計画を保存しました。${plan.accelerator==='NvidiaTeslaT4'?'機種はT4 × 2です。実験の要求は1台で、実使用数は未確認です。':''}sourceと依存wheelは合計${largeKaggleDraft ? `${plan.dataset_source_wheel_bytes_limit / (1024 ** 3)} GiB` : '64 MiB'}までです。GPUセッションの時間上限には、結果の保存に最大60秒を確保します。準備と実験に使える時間はそれより短くなります。CPU準備は最大600秒、Dataset送信は最大${plan.dataset_upload_runtime_seconds}秒、kernel投入は最大60秒${largeKaggleDraft ? '、Dataset照合は最大300秒' : ''}として同じ予算枠で見積もります。通常の結果取得は合計64 MiB・12秒以内で、大きなcheckpointは回収できない場合があります。制御関数・通信・保存等の料金は別です。` +
        (plan.experiment_overlay ? "実験設定と依存lockはこの計画に保存し、リポジトリは変更しません。" : "") +
        (plan.manifest?.kaggle_runtime_packages || plan.kaggle_runtime_packages ? "指定された組み込みパッケージはバージョン確認のみでハッシュ固定されず、他の組み込みパッケージも参照できます。" : "") +
        (executableNow ? "送信時にquota・権限・実行経路を再確認します。" : "quota・権限・実行経路が未確認のため、まだ送信できません。")
      : !admission
      ? "学習計画は保存しましたが、現在この条件の実行受付は停止中です。"
      : !gpuBudgetReady
      ? "Modal GPUの共通受付またはアカウント予算ポリシーを確認できないため、送信できません。"
      : !providerConfigured
      ? "学習計画は保存しましたが、実行アダプターが設定されていません。"
      : authorized
      ? "学習計画を保存しました。所有者確認済みなので、このplanを送信できます。"
      : mcpSubmitAuthorization
      ? "学習計画を保存しました。このMCPクライアントから送信するときに、固定commit・GPU・予算上限を1回だけ確認します。"
      : "学習計画を保存しました。送信前にauthorization_urlを開き、このplanの有料実行を確認してください。Modalへのログインは不要です。",
    machine_state: { ...plan, ...(kaggleDraft ? { ...kaggleMachine(plan.accelerator), dataset_limit: largeKaggleDraft
        ? {...ownerKaggleDatasetLimit(),max_source_and_wheel_bytes:plan.dataset_source_wheel_bytes_limit,
          readback_timeout_seconds:plan.dataset_verification_runtime_seconds} : ownerKaggleDatasetLimit(),
      result_collection_reserve_seconds: Math.min(60, Math.floor(plan.runtime_seconds / 3)),
      setup_and_execution_max_seconds: plan.runtime_seconds - Math.min(60, Math.floor(plan.runtime_seconds / 3)) } : {}),
      ...(hfDraft ? { ...preflightLimit?.details, submission_preflight_available:executableNow, provider_cost_cap_verified: false, prepaid_credit_spend_possible: true,
        execution_blockers: executableNow ? [] : preflightLimit ? [preflightLimit.reason] : ['source_transport_unverified', 'isolation_unverified',
        'quota_unverified', 'result_recovery_unverified'] } : {}),
      ...(runpodDraft ? { dependency_transfer:transfer, ...(!fundedRunpod ? unverifiedRunpodCost() : {}),provider_cost_cap_verified:fundedRunpod && !prepaidPlan(plan),
        ...(prepaidPlan(plan)?{prepaid_account_bound_verified:fundedRunpod,exact_paid_plan_approval_required:true}:{}),...(preflightLimit && runpodWait?{suggested_poll_seconds:180,submitted:false}:{}),
        execution_blockers:executableNow?[]:preflightLimit?[preflightLimit.reason]:[...(fundedRunpod?[]:['provider_charge_bound_unverified']),'owner_adapter_unverified',
        'provider_price_unverified','source_transport_unverified','isolation_unverified','cleanup_unverified'] } : {}),
      ...(kaggleDraft ? { ...preflightLimit?.details, submission_preflight_available:executableNow, provider_readiness:'unverified' } : {}),
      executable: kaggleDraft || hfDraft ? false : executableNow, run_id: existing.id,
      plan_fingerprint: fingerprint, idempotency_key: key, expires_at: existing.expires_at, state,
      ...(runpodDraft ? planDeadlineJst(existing.expires_at) : {}),
      authorization_state: !admission || !gpuBudgetReady ? "unavailable" : authorized ? "authorized" : "required",
      ...(admission && gpuBudgetReady && providerConfigured && !authorized && state === "prepared" && !mcpSubmitAuthorization
        ? { authorization_url: trainingAuthorizationUrl(existing.id, fingerprint) } : {}) } };
}

