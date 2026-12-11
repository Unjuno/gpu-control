import { readTrainingSourceContract, inlineTrainingSourceContract, probeTrainingEntrypoint } from './training_contract.js';
import { ownerKaggleDatasetLimit } from './training_policy.js';
import { sha256Hex } from './sha256.js';
import { findTrainingBranchCandidates } from './training_branch_candidates.js';

const PUBLIC_SOURCE_ERRORS = new Set(['TRAINING_SOURCE_INVALID', 'TRAINING_GITHUB_RATE_LIMITED',
  'TRAINING_EXPERIMENT_MANIFEST_NOT_FOUND', 'TRAINING_EXPERIMENT_MANIFEST_TOO_LARGE',
  'TRAINING_EXPERIMENT_MANIFEST_INVALID', 'TRAINING_GITHUB_RESPONSE_INVALID', 'TRAINING_SOURCE_FILE_INVALID',
  'TRAINING_EXPERIMENT_OVERLAY_CONFLICT']);

function selectedRuntimePackages(names, manifest, lockBytes) {
  if (names === undefined) return null;
  if (!Array.isArray(names) || names.length < 1 || names.length > 32 || new Set(names).size !== names.length ||
      names.some(name => typeof name !== 'string' || name.length > 128 || !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(name)))
    throw new Error('INVALID_ARGUMENTS');
  const packages={...(manifest.kaggle_runtime_packages || {})}, versions=new Map();
  for (const raw of new TextDecoder('utf-8',{fatal:true}).decode(lockBytes).split(/\r?\n/)) {
    const match=/^([A-Za-z0-9][A-Za-z0-9_.-]{0,127})==([A-Za-z0-9][A-Za-z0-9.!+_-]{0,127})\s/.exec(raw.trim());
    if (match) versions.set(match[1].replace(/[-_.]+/g,'-').toLowerCase(),match[2]);
  }
  for (const name of names) {
    const version=versions.get(name);
    if (!version || Object.hasOwn(packages,name) && packages[name] !== version)
      throw new Error('KAGGLE_RUNTIME_PACKAGE_NOT_IN_LOCK');
    packages[name]=version;
  }
  if (Object.keys(packages).length > 32) throw new Error('KAGGLE_RUNTIME_PACKAGE_NOT_IN_LOCK');
  return {names:[...names].sort(),packages:Object.fromEntries(Object.entries(packages).sort(([a],[b])=>a.localeCompare(b)))};
}

/** Inspect immutable owner-selected inputs for the forthcoming free-provider lanes.
 * This builds a candidate only; it does not authorize, quote or start a job. */
export async function inspectOwnerFreePlan(source, args, getSourceToken, fetchImpl = fetch) {
  const provider = args.provider ?? 'kaggle';
  if (!['kaggle', 'huggingface_space'].includes(provider)) throw new Error('INVALID_ARGUMENTS');
  let contract, token;
  try {
    token = await getSourceToken(source.repository);
    contract = args.experiment_manifest !== undefined || args.dependency_lock_text !== undefined
      ? await inlineTrainingSourceContract(source.repository,source.commit,args.experiment_manifest,args.dependency_lock_text,fetchImpl,token)
      : await readTrainingSourceContract(source.repository, source.commit, fetchImpl, token);
    if (!contract.entrypoint_presence) contract.entrypoint_presence = await probeTrainingEntrypoint(
      source.repository, source.commit, contract.manifest.entrypoint, fetchImpl, token);
  } catch (error) {
    const branches = error?.message === 'TRAINING_EXPERIMENT_MANIFEST_NOT_FOUND'
      ? await findTrainingBranchCandidates(source, provider, token, fetchImpl) : null;
    return { schema_version: 2, status: 'blocked',
      human_summary: branches?.candidates.length
        ? '指定commitに実験設定はありません。設定を持つ別ブランチ候補を確認しました。commitは変更しておらず、実験も開始していません。'
        : branches?.available_branches.length
        ? '指定commitに実験設定はありません。ほかのブランチは存在しますが、実験の準備ができているとは確認できていません。commitは変更しておらず、実験も開始していません。'
        : error?.message === 'TRAINING_EXPERIMENT_OVERLAY_CONFLICT'
        ? '指定commitに同名の設定ファイルがあるため、一時計画で上書きできません。既存設定を確認してください。実験は開始していません。'
        : error?.message === 'TRAINING_SOURCE_FILE_INVALID'
        ? '指定commitに実行するPythonファイルが見つかりません。実験は開始していません。'
        : '固定commitの実験manifestと依存lockを確認できません。実験は開始していません。',
      machine_state: { provider, repository: source.repository, commit: source.commit,
        paid_fallback_allowed: false, execution_available: false,
        ...(branches ? {branch_search:branches.state,branch_candidates:branches.candidates,
          available_branches:branches.available_branches} : {}) },
      next_allowed_actions: branches?.available_branches.length ? ['training_register'] : [],
      blocking_reason: PUBLIC_SOURCE_ERRORS.has(error?.message)
        ? error.message : 'TRAINING_GITHUB_LOOKUP_FAILED' };
  }
  const { bytes: _lockBytes, ...dependencyLock } = contract.dependency_lock;
  const missing = contract.source_readiness.missing.filter((key) =>
    !(contract.manifest.task === 'evaluate' && key === 'checkpoint_output'));
  const sourceReadiness = { ...contract.source_readiness, missing, ready: missing.length === 0,
    checkpoint_output_required: contract.manifest.task !== 'evaluate' };
  const common = { provider, repository: source.repository, commit: source.commit,
    registration_id: source.registration_id, manifest: contract.manifest,
    manifest_sha256: contract.manifest_sha256, dependency_lock: dependencyLock,
    source_readiness: sourceReadiness, paid_fallback_allowed: false, execution_available: false,
    ...(provider === 'kaggle' ? { dataset_limit: ownerKaggleDatasetLimit() } : {}) };
  if (!sourceReadiness.ready) return { schema_version: 2, status: 'blocked',
    human_summary: '固定commitは確認しましたが、実験manifestまたは依存lockに不足があります。',
    machine_state: common, next_allowed_actions: [], blocking_reason: 'TRAINING_MANIFEST_OR_LOCK_INVALID' };
  let runtimeSelection=null;
  if (args.kaggle_runtime_package_names !== undefined) {
    if (provider !== 'kaggle') throw new Error('INVALID_ARGUMENTS');
    try { runtimeSelection=selectedRuntimePackages(args.kaggle_runtime_package_names,contract.manifest,contract.dependency_lock.bytes); }
    catch { return {schema_version:2,status:'blocked',human_summary:'指定した組み込みパッケージと固定lockが一致しません。実験は開始していません。',
      machine_state:common,next_allowed_actions:[],blocking_reason:'KAGGLE_RUNTIME_PACKAGE_NOT_IN_LOCK'}; }
  }
  if (provider !== 'kaggle' && contract.manifest.kaggle_runtime_packages) return {
    schema_version: 2, status: 'blocked', human_summary: 'Kaggle組み込み依存は他のプロバイダーでは使用できません。',
    machine_state: common, next_allowed_actions: [], blocking_reason: 'PROVIDER_RUNTIME_PACKAGES_UNSUPPORTED' };
  if (provider === 'huggingface_space' && contract.manifest.task !== 'evaluate') return {
    schema_version: 2, status: 'blocked', human_summary: 'ZeroGPU候補は短時間の評価用です。学習へ切り替えていません。',
    machine_state: common, next_allowed_actions: [], blocking_reason: 'ZERO_GPU_EVALUATION_ONLY' };
  // The current source manifest supports 3.11–3.13, while ZeroGPU currently
  // documents 3.10.13 and 3.12.12 (checked 2026-12-11). Only 3.12 overlaps:
  // https://huggingface.co/docs/hub/spaces-zerogpu#supported-versions
  // This is not proof that a Space has the right Python or can execute the code.
  if (provider === 'huggingface_space' && contract.manifest.python_version !== '3.12') return {
    schema_version: 2, status: 'blocked',
    human_summary: 'ZeroGPUの現在の対応Pythonと実験設定が一致しません。manifestではPython 3.12を指定してください。',
    machine_state: { ...common, supported_manifest_python_versions: ['3.12'],
      provider_runtime_version: 'unverified' }, next_allowed_actions: [],
    blocking_reason: 'ZERO_GPU_PYTHON_VERSION_UNSUPPORTED' };
  const runtime = args.runtime_seconds ?? (provider === 'kaggle' ? 300 : 60);
  if (!Number.isSafeInteger(runtime) || runtime < 1 || runtime > (provider === 'huggingface_space' ? 60 : 3000) ||
      args.max_cost_microusd !== undefined && args.max_cost_microusd !== 0) {
    return { schema_version: 2, status: 'blocked',
      human_summary: '無料GPU候補は無料枠のみで、指定した時間またはGPU費用条件を受け付けられません。',
      machine_state: common, next_allowed_actions: [], blocking_reason: 'FREE_PROVIDER_PLAN_INVALID' };
  }
  const profile = contract.manifest.gpu_profiles.includes('T4') ? 'T4' : 'L4';
  const executionSpecId = (await sha256Hex(`${source.registration_id}:${contract.manifest_sha256}:${dependencyLock.sha256}`)).slice(0, 32);
  if (args.execution_spec_id !== undefined && args.execution_spec_id !== executionSpecId) {
    return { schema_version: 2, status: 'blocked', human_summary: '固定commitの実験設定が指定と一致しません。',
      machine_state: common, next_allowed_actions: [], blocking_reason: 'TRAINING_CONFIGURATION_NOT_FOUND' };
  }
  return { schema_version: 2, status: 'blocked',
    human_summary: provider === 'kaggle'
      ? 'Kaggleのsourceと依存wheelは合計64 MiBまでです。実サイズはCPU準備時に確定し、超過時は投入前に停止します。CPU準備には費用が生じ得ます。' +
        (contract.manifest.kaggle_runtime_packages || runtimeSelection ? '指定された組み込みパッケージはバージョンを確認しますが、バイナリはハッシュ固定されず、他の組み込みパッケージも参照できます。' : '') +
        'quotaと投入経路が未確認のため実行できません。'
      : '固定commitからmanifestと依存lockを読み、実行ファイルの存在を確認しました。ファイルの種類、GPU互換性、quota、投入経路は未確認のため実行できません。準備・制御処理には別料金が生じ得ます。',
    machine_state: { ...common, candidate_plan: { execution_kind: 'owner_selected_python',
      execution_spec_id: executionSpecId, repository: source.repository, commit: source.commit,
      manifest_sha256: contract.manifest_sha256, dependencies_lock: contract.manifest.dependencies_lock,
      ...(contract.experiment_overlay ? {experiment_overlay:contract.experiment_overlay} : {}),
      lock_sha256: dependencyLock.sha256, entrypoint: contract.manifest.entrypoint,
      arguments: contract.manifest.arguments || [],
      entrypoint_presence: contract.entrypoint_presence || 'unverified',
      task: contract.manifest.task, python_version: contract.manifest.python_version,
      gpu: provider === 'kaggle' ? profile : 'provider_dynamic',
      accelerator: provider === 'kaggle' ? (profile === 'T4' ? 'NvidiaTeslaT4' : 'NvidiaL4') : 'ZeroGPU', runtime_seconds: runtime,
      requested_gpu_cost_ceiling_microusd: 0, quota_state: 'unverified', paid_fallback_allowed: false,
      gpu_compatibility: 'unverified', runtime_eligibility: 'unverified',
      ...(provider === 'kaggle' && contract.manifest.kaggle_runtime_packages ? {
        runtime_packages: contract.manifest.kaggle_runtime_packages,
        runtime_package_provenance: 'provider_managed_version_check_required_not_hash_pinned',
        ambient_runtime_packages_visible: true,
      } : {}),
      ...(runtimeSelection ? {kaggle_runtime_package_names:runtimeSelection.names,
        runtime_packages:runtimeSelection.packages,
        runtime_package_provenance:'provider_managed_version_check_required_not_hash_pinned',
        ambient_runtime_packages_visible:true} : {}),
      staging_and_control_cost: 'not_quoted', provider_runtime_image: 'provider_managed_unpinned' } },
    next_allowed_actions: [], blocking_reason: 'OWNER_SELECTED_PROVIDER_NOT_READY' };
}

