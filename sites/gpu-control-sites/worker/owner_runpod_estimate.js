import {runpodInputLimits} from './owner_runpod_input_limits.js';
import {NO_WHEELS} from './standalone_evaluation.js';
import {PUBLIC_WHEELS} from './owner_runpod_wheels.generated.js';
import {validateDependencyLock} from './training_contract.js';

// Never send lock data to an index during preview. Only exact public wheel
// pins for the target platform contribute. Other entries have unknown size.
export function publicWheelEstimate(bytes, pythonVersion) {
  if (pythonVersion!=='3.12' || !validateDependencyLock(bytes)) return null;
  let packages=0, matched=0, total=0, largest=0;
  for (const line of new TextDecoder().decode(bytes).split(/\r?\n/)) {
    const raw=line.trim();
    if (!raw || raw.startsWith('#')) continue;
    packages++;
    const [requirement,...hashes]=raw.split(/\s+/);
    const [name,version]=requirement.split('==');
    const release=name.replace(/[-_.]+/g,'-').toLowerCase()+'=='+version;
    if (!Object.hasOwn(PUBLIC_WHEELS,release)) continue;
    const [digest,size]=PUBLIC_WHEELS[release];
    if (!hashes.includes('--hash=sha256:'+digest)) continue;
    matched++;
    largest=Math.max(largest,size);
    total+=size;
  }
  if (!matched) return null;
  return {source:'pypi_linux_x86_64_cp312',matched_packages:matched,total_packages:packages,
    matched_bytes:total,largest_matched_bytes:largest,estimated_total_bytes:matched===packages?total:null};
}

export function describeRunpodTransfer(transfer) {
  if (transfer.size_check==='no_wheels') return ' 追加パッケージはありません。';
  const limits=` 依存パッケージは1個1 GiB、合計${transfer.wheelhouse_limit_bytes/1024**3} GiBまでです。`;
  const estimate=transfer.public_metadata;
  if (!estimate) return limits+'実サイズは未確認です。';
  const coverage=estimate.estimated_total_bytes===null
    ? `${estimate.total_packages}件中${estimate.matched_packages}件の小計（総量不明）`
    : `全${estimate.total_packages}件の合計`;
  const size=estimate.matched_bytes<1024**2 ? `${estimate.matched_bytes} バイト`
    : `約${(estimate.matched_bytes/1024**3).toFixed(3)} GiB`;
  const warning=estimate.estimated_over_limit
    ? '現在の上限を超える見込みです。依存構成か対応容量を見直してから実行してください。' : '';
  return limits+`公開ファイルのハッシュ照合で${coverage}は${size}です。${warning}準備時の実測はまだです。`;
}

// Only the trusted CPU stage selects and verifies the actual platform wheels.
// The number of bytes in requirements.lock is never a download estimate.
export function runpodDependencyTransfer(plan, metadata=null) {
  const profile=runpodInputLimits(plan);
  const empty=plan?.experiment_overlay?.lock_text===NO_WHEELS;
  return {wheelhouse_limit_bytes:profile.wheels,per_wheel_limit_bytes:1024**3,
    ...(!empty && metadata ? {public_metadata:{...metadata,
      estimated_over_limit:metadata.matched_bytes>profile.wheels || metadata.largest_matched_bytes>1024**3
        ? true : metadata.estimated_total_bytes===null ? null : false}} : {}),
    wheelhouse_bytes:empty?0:null, size_check:empty?'no_wheels':'pending_staging',
    automatic_fallback_allowed:false};
}

// Display metadata only. Never copy any of this into a plan or a release.
// The current queue, catalog and remaining balance cannot prove this bound.
export const RUNPOD_ESTIMATE_NOTICE =
  '自動再試行・再起動・待機・保存・制御を含む1件の請求上限を確認できないため、見積もりのみです。' +
  'この見積もりは承認しても実行できません。';

export function unverifiedRunpodCost() {
  return {
    estimate_only:true, execution_available:false, approval_available:false,
    execution_blocker:'RUNPOD_COST_BOUND_UNVERIFIED',
    release_requirements:['per_job_charge_limit','no_automatic_retries','reserved_prepaid_balance',
      'no_overage_or_auto_top_up','startup_idle_restart_storage_control_and_transfer_covered'],
  };
}
