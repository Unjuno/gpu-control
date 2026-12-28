import { ownerRunpodPipelineConfigured,runpodStorageReadiness } from './owner_runpod_admission.js';
import { describeOwnerRunpodQueue,runpodCapacityWait,runpodDispatchInventoryClear } from './owner_runpod_workers.js';
import { observeOwnerRunpodPool } from './owner_runpod_offer_reader.js';
import { inlineTrainingSourceContract, probeTrainingEntrypoint, readTrainingSourceContract } from './training_contract.js';
import { publicWheelEstimate } from './owner_runpod_estimate.js';
import { PREPAID_SCOPE } from './owner_runpod_prepaid.js';
import { sha256Hex } from './sha256.js';
import { verifyOwnerRunpodEndpointAccess } from './owner_runpod_status_transport.js';

const SOURCE_ERRORS = new Set(['TRAINING_SOURCE_INVALID', 'TRAINING_GITHUB_RATE_LIMITED',
  'TRAINING_EXPERIMENT_MANIFEST_NOT_FOUND', 'TRAINING_EXPERIMENT_MANIFEST_TOO_LARGE',
  'TRAINING_EXPERIMENT_MANIFEST_INVALID', 'TRAINING_GITHUB_RESPONSE_INVALID', 'TRAINING_SOURCE_FILE_INVALID']);

/** Report only connectivity of the configured owner endpoint. A healthy
 * endpoint does not establish capacity, isolation, pricing, or permission to
 * submit; never expose the credential or provider response. */
export async function addOwnerRunpodAccessEvidence(env, preview, verify=verifyOwnerRunpodEndpointAccess) {
  if (!preview?.machine_state || !env?.OWNER_RUNPOD_ENDPOINT_ID || !env?.RUNPOD_OWNER_API_KEY) return preview;
  try {
    const queue=await verify(env,{observeQueue:true,observeWorkers:true});
    if (queue && typeof queue==='object') {
      preview.machine_state.owner_endpoint_queue=queue;
      preview.human_summary=(preview.human_summary||'')+describeOwnerRunpodQueue(queue);
    }
    preview.machine_state.owner_endpoint_access='verified';
  } catch {
    preview.machine_state.owner_endpoint_access='unverified';
  }
  if (preview.machine_state.owner_endpoint_access==='verified' && preview.machine_state.source_readiness?.ready) {
    const snapshot=await observeOwnerRunpodPool(env);
    if (snapshot) {
      preview.machine_state.pool_observation=snapshot;
      if(snapshot.initialization_assumption_only) preview.human_summary+=' 初期化時間をAPIで確認できないため420秒を仮定した試算です。実行には使えません。';
      else if(!snapshot.worker_budget_matches) preview.human_summary+=' ワーカー数・起動時間・待機時間の設定を見積条件と照合できないため、計画を保存できません。';
      const mismatch=({target_mismatch:'GPUまたはイメージ',execution_timeout:'実行時間',
        storage_or_ports:'ストレージ・ポート・レジストリ',startup_command:'起動コマンド',
        worker_environment:'ワーカーの環境設定'})[snapshot.endpoint_configuration];
      if(mismatch) preview.human_summary+=' RunPodの'+mismatch+'が実行条件と一致しないため、送信できません。';
      if(snapshot.shared_pool) preview.human_summary+=snapshot.eligible_count===1 &&
        snapshot.endpoint_configuration==='matched' ? ' 選択可能なGPUは1機種です。実機は実行時に照合します。' :
        ' 共有GPUプールのため、実際の機種と課金上限は保証されません。';
    }
  }
  return preview;
}

/** Inspect only the selected source. This does not prepare or execute a RunPod job. */
export async function inspectOwnerRunpodSource(source, args, getSourceToken, fetchImpl = fetch) {
  const basic = { provider:'runpod_gpu', repository:source.repository, commit:source.commit,
    registration_id:source.registration_id, execution_available:false, paid_fallback_allowed:false };
  let contract;
  try {
    const token = await getSourceToken(source.repository);
    contract = args.experiment_manifest !== undefined || args.dependency_lock_text !== undefined
      ? await inlineTrainingSourceContract(source.repository,source.commit,args.experiment_manifest,args.dependency_lock_text,fetchImpl,token,"runpod_gpu")
      : await readTrainingSourceContract(source.repository,source.commit,fetchImpl,token,"runpod_gpu");
    if (!contract.entrypoint_presence) contract.entrypoint_presence = await probeTrainingEntrypoint(
      source.repository,source.commit,contract.manifest.entrypoint,fetchImpl,token);
  } catch (error) {
    return {schema_version:2,status:'blocked',human_summary:'指定commitの実験設定と実行ファイルを確認できません。実験は開始していません。',
      machine_state:basic,next_allowed_actions:[],
      blocking_reason:SOURCE_ERRORS.has(error?.message) ? error.message : 'TRAINING_GITHUB_LOOKUP_FAILED'};
  }
  const {bytes:lockBytes,...dependencyLock} = contract.dependency_lock;
  const missing=contract.source_readiness.missing.filter((key) =>
    !(contract.manifest.task==='evaluate' && key==='checkpoint_output'));
  const sourceReadiness={...contract.source_readiness,missing,ready:missing.length===0,
    checkpoint_output_required:contract.manifest.task!=='evaluate'};
  const common = {...basic,manifest:contract.manifest,manifest_sha256:contract.manifest_sha256,
    ...(contract.experiment_overlay ? {experiment_overlay:contract.experiment_overlay} : {}),
    dependency_lock:dependencyLock,source_readiness:sourceReadiness,
    entrypoint_presence:contract.entrypoint_presence};
  if (!sourceReadiness.ready) return {schema_version:2,status:'blocked',
    human_summary:'固定commitのmanifestまたは依存lockに不足があります。実験は開始していません。',
    machine_state:common,next_allowed_actions:[],blocking_reason:'TRAINING_MANIFEST_OR_LOCK_INVALID'};
  if (contract.manifest.kaggle_runtime_packages) return {schema_version:2,status:'blocked',
    human_summary:'Kaggle専用の組み込み依存はRunPodでは使用できません。',machine_state:common,
    next_allowed_actions:[],blocking_reason:'PROVIDER_RUNTIME_PACKAGES_UNSUPPORTED'};
  const specId = (await sha256Hex(`${source.registration_id}:${contract.manifest_sha256}:${dependencyLock.sha256}`)).slice(0,32);
  if (args.execution_spec_id !== undefined && args.execution_spec_id !== specId) return {
    schema_version:2,status:'blocked',human_summary:'指定された実験設定が固定commitと一致しません。',
    machine_state:common,next_allowed_actions:[],blocking_reason:'TRAINING_CONFIGURATION_NOT_FOUND'};
  const estimate=publicWheelEstimate(lockBytes,contract.manifest.python_version);
  return {schema_version:2,status:'blocked',
    human_summary:'選択したGitHub commitの実験設定を確認しました。計画の保存やGPUの確保は行っていません。',
    machine_state:{...common,...(estimate ? {dependency_transfer:{public_metadata:estimate}} : {}),
      execution_spec_id:specId,provider_quote:'unverified',isolation:'unverified',
      artifact_recovery:'unverified',cleanup:'unverified',provider_charge_hard_capped:false,
      ...(args.runtime_seconds !== undefined ? {requested_runtime_seconds:args.runtime_seconds} : {}),
      ...(args.max_cost_microusd !== undefined ? {requested_max_cost_microusd:args.max_cost_microusd} : {})},
    next_allowed_actions:[],blocking_reason:'OWNER_RUNPOD_ADAPTER_NOT_READY'};
}

// Explain the expiry of a previous review only for the same preview. This
// never returns the record, its old amount or any executable plan fields.
// Only the live funding checks can offer an opt-in to the prepaid balance.
function expiredPrepaidReview(env,m,now) {
  const raw=env.OWNER_RUNPOD_COST_EVIDENCE,p=m.pool_observation;
  if (m.prepare_effect!=='save_estimate_only' || typeof raw!=='string' || raw.length>4096) return false;
  try {
    const r=JSON.parse(raw);
    return r?.scope===PREPAID_SCOPE && typeof r.evidence_sha256==='string' && /^[a-f0-9]{64}$/.test(r.evidence_sha256) &&
      r.prepaid_only===true && r.auto_top_up===false && r.overage_allowed===false &&
      Number.isSafeInteger(r.observed_at) && r.observed_at>0 &&
      Number.isSafeInteger(r.expires_at) && r.observed_at<r.expires_at && r.expires_at<=now &&
      r.expires_at-r.observed_at<=3600 && r.repository===m.repository && r.commit===m.commit &&
      r.manifest_sha256===m.manifest_sha256 && r.lock_sha256===m.dependency_lock.sha256 &&
      r.task===m.manifest.task && r.entrypoint===m.manifest.entrypoint &&
      r.runtime_seconds===m.requested_runtime_seconds && r.compute_reservation_microusd===m.requested_max_cost_microusd &&
      r.endpoint_id===env.OWNER_RUNPOD_ENDPOINT_ID && r.stage_image===env.OWNER_RUNPOD_STAGE_IMAGE_ID &&
      r.image_digest===p.owner_image_digest && r.gpu_profile===p.observed_gpu_profile &&
      r.hourly_microusd===Number(env.OWNER_RUNPOD_MAX_HOURLY_MICROUSD) &&
      p.max_observed_hourly_microusd<=r.hourly_microusd;
  } catch {return false;}
}

// Public presentation only. Internal approval and submit still re-derive
// the exact draft, budget, inventory, and job identity for every request.
export async function presentRunpodPreview(env,preview) {
  const m=preview?.machine_state,p=m?.pool_observation;
  if (preview?.blocking_reason!=='OWNER_RUNPOD_ADAPTER_NOT_READY' ||
      !m?.source_readiness?.ready || !ownerRunpodPipelineConfigured(env)) return preview;
  const now=Math.floor(Date.now()/1000);
  const matched=m.owner_endpoint_access==='verified' && p?.endpoint_configuration==='matched' &&
    p.eligible_count===1 && p.worker_budget_matches===true;
  const expires=Number(env.OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT);
  const priceExpired=matched && !m.plan_prepare_available && Number.isSafeInteger(expires) &&
    expires>0 && expires<=now && env.OWNER_RUNPOD_CATALOG_DRAFT_ENABLED!=='true';
  if ((!m.plan_prepare_available && !priceExpired) || (await runpodStorageReadiness(env.DB)).standard!==true)
    return preview;
  const wait=matched && runpodCapacityWait(m.owner_endpoint_queue);
  const waitFields=wait ? {capacity_wait_reason:wait.reason,suggested_poll_seconds:180,
    approval_available:false,submitted:false} : {};
  if (priceExpired) {
    const action=(wait?wait.summary:'')+'RunPodの単価の確認期限が切れています。運用側で現在の機種と単価を再確認するまで、計画の保存・承認・送信はできません。';
    return {...preview,status:'blocked',human_summary:action+' '+preview.human_summary,next_allowed_actions:wait?['training_preview']:[],
      machine_state:{...m,owner_action:action,operator_review_required:'price_review_expired',
        submitted:false,execution_available:false,approval_available:false,paid_plan_prepare_available:false,...waitFields}};
  }
  const issue=!matched ? 'RUNPOD_ENDPOINT_UNVERIFIED'
    : !m.prepaid_option && m.provider_charge_hard_capped!==true &&
      m.compute_budget?.provider_charge_hard_capped!==true ? 'RUNPOD_COST_BOUND_UNVERIFIED'
    : wait?.reason || (!runpodDispatchInventoryClear(m.owner_endpoint_queue) ? 'RUNPOD_QUEUE_NOT_EMPTY_OR_UNKNOWN' : null);
  const retry=issue && issue===wait?.reason;
  const estimate=issue==='RUNPOD_COST_BOUND_UNVERIFIED';
  const expired=estimate && expiredPrepaidReview(env,m,now);
  const action=(wait && estimate ? wait.summary : '')+(expired?
    'このファイルの前払い条件の確認期限が切れています。運用側で現在の残高・自動入金の無効・未精算費用・準備枠を再確認する必要があります。'+
    'キーの再発行は不要です。今は見積もりのみで、送信には新しい計画ごとの承認が必要です。' :
    retry?wait.summary : estimate?'このファイルと費用条件は見積もり専用です。有料計画への承認や送信はできません。' :
    issue?'現在のワーカーまたはキューを実行条件と照合できません。新規送信はしないでください。' :
    '固定条件で計画を作成できます。送信にはその計画に対する個別承認が必要です。');
  return {...preview,status:issue?'blocked':'ok',blocking_reason:issue,
    next_allowed_actions:wait || (issue && !estimate)?['training_preview']:['training_prepare'],
    human_summary:action+' '+preview.human_summary,
    machine_state:{...m,execution_available:false,paid_plan_prepare_available:!issue,owner_action:action,
      ...(expired?{operator_review_required:'prepaid_review_expired',submitted:false}:{}),
      ...waitFields,
    }};
}
