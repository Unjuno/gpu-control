// Kernel version and provider phase come from the validated private
// notebook read, never from a script's stdout or from the reservation.
export function kagglePhase(state,phase) {
  if (state==='staging' && ['queued','pending'].includes(phase) ||
      state==='running' && phase==='running' ||
      state==='cleanup_pending' && ['complete','error','cancelled'].includes(phase)) return phase;
  return null;
}

export function kaggleProgress(observation) {
  const phase=kagglePhase(observation?.state,observation?.kaggle_phase);
  if (!phase) return {};
  return {provider_state:phase,provider_kernel_version:1,resubmit_allowed:false,
    ...(['complete','error','cancelled'].includes(phase)?{provider_terminal_state:phase,
      provider_session_state:'terminal',resource_release_verified:false}:
      {provider_session_state:phase==='running'?'running':'queued',
       suggested_poll_seconds:phase==='running'?30:180})};
}

export function kaggleSummary(phase) {
  switch (phase) {
    case 'queued': case 'pending': return 'Kaggleが非公開NotebookのVersion 1を受け付け、GPUの順番待ちです。再送せず同じ実験を追跡します。';
    case 'running': return 'KaggleでVersion 1を実行中です。実際のGPU使用は結果で確認します。';
    case 'complete': return 'KaggleでVersion 1の処理が終了しました。同じ実験の結果を取得してください。資源の解放は未確認です。';
    case 'error': return 'KaggleでVersion 1がエラー終了しました。同じ実験の診断を確認してください。';
    case 'cancelled': return 'KaggleでVersion 1のキャンセルを確認しました。資源の解放は未確認です。';
    default: return null;
  }
}

// Preparation is distinct from an observed Notebook state. In particular,
// a Dataset receipt does not prove that the Notebook mounted it or ran.
export function kagglePreparationSummary(phase, unknown) {
  switch (phase) {
    case 'source_ready': return 'Kaggle用のソースを準備しました。Notebookの受付は未確認です。';
    case 'source_failed': return 'Kaggle用のソース準備に失敗しました。再送せず同じ実験の状態を確認してください。';
    case 'dataset_unconfirmed': return 'KaggleのDatasetの準備は未確認です。再送せず同じ実験を照合してください。';
    case 'dataset_verification_stopped_unverified': return 'KaggleのDataset照合用Sandboxは停止しました。内容と資源解放は未確認です。再送しないでください。';
    case 'dataset_ready': return 'KaggleのDatasetは照合済みです。Notebookの受付とGPU実行は未確認です。同じ実験の状態を確認してください。';
    case 'kernel_unconfirmed':
    case 'kernel_submitted': return 'KaggleのNotebookの実行状態は未確認です。再送せず同じ実験を照合してください。';
    default: return unknown ? 'Kaggleの実行状態と資源解放は未確認です。再送せず同じ実験を照合してください。' : null;
  }
}

// NvidiaTeslaT4 selects the Kaggle T4 x2 machine. One requested device
// does not prove the number allocated to, visible to, or used by the code.
// https://github.com/Kaggle/kaggle-cli/blob/main/skills/references/kernels.md
export function kaggleMachine(accelerator) {
  return accelerator==='NvidiaTeslaT4'?{provider_machine:'T4 x2',machine_gpu_count:2,
    requested_gpu_count:1,used_gpu_count:null}:{};
}

// A confirmed notebook end plus a saved output is sufficient for reading a
// result. It does not authorize another job or certify resource reclamation.
export async function hasKaggleCompletion(db,owner,run,fingerprint) {
  try {
    const row=await db.prepare(`SELECT h.provider_state FROM owner_kaggle_kernel_observations h
      JOIN owner_provider_operation_claims k
      ON (h.plan_id,h.owner_id,h.fingerprint,h.binding_sha256,h.provider_version)=
         (k.plan_id,k.owner_id,k.fingerprint,k.binding_sha256,k.provider_version)
      WHERE h.plan_id=? AND h.owner_id=? AND h.fingerprint=? AND k.operation='kaggle_kernel_push'
        AND k.state='completed' AND h.provider_version=1`).bind(run,owner,fingerprint).first();
    return row?.provider_state==='complete';
  } catch {return false;}
}
