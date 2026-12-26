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
