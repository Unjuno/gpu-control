import {runpodInputLimits} from './owner_runpod_input_limits.js';
import {NO_WHEELS} from './standalone_evaluation.js';

// Only the trusted CPU stage selects and verifies the actual platform wheels.
// The number of bytes in requirements.lock is never a download estimate.
export function runpodDependencyTransfer(plan) {
  const profile=runpodInputLimits(plan);
  const empty=plan?.experiment_overlay?.lock_text===NO_WHEELS;
  return {wheelhouse_limit_bytes:profile.wheels,per_wheel_limit_bytes:1024**3,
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
