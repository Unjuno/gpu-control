import { validTensorObservation } from './owner_hf_result.js';

// The list and individual status must interpret the same ledger row alike.
// Keep the full observation private to status. List callers project fields.
export function readProviderResult(value) {
  if (typeof value !== "string" || value.length > 65536) return null;
  try {
    const result = JSON.parse(value);
    return result && ["succeeded", "completed_gpu_unverified", "failed", "cancelled"].includes(result.state) ? result : null;
  } catch { return null; }
}

export function readProviderObservation(value) {
  if (typeof value !== "string" || value.length > 32768) return null;
  try {
    const observation = JSON.parse(value);
    return observation && ["staging", "running", "cleanup_pending", "cancel_requested", "cancelled",
      "succeeded", "completed_gpu_unverified", "failed", "uncertain"].includes(observation.state) &&
      Number.isInteger(observation.observed_at) ? observation : null;
  } catch { return null; }
}

// Project only observed events, never model output, identifiers or an
// inference that the entire script ran on GPU or the allocation was released.
export function savedGpuObservation(run, result, fingerprint, revision) {
  if (result?.state!=='completed_gpu_unverified' || result.execution_kind!=='owner_selected_python' ||
      result.gpu_used!==null || result.exit_code!==0 || typeof fingerprint!=='string' || !/^[a-f0-9]{64}$/.test(fingerprint)) return {};
  const summary = kind => ({kind, whole_workload_verified:false});
  if (run.provider==='huggingface_space' && run.task==='evaluate') {
    const o=result.hf_tensor_observation;
    if (validTensorObservation(o,run.run_id,fingerprint,revision,result.report_sha256))
      return {gpu_observation:{...summary('synchronized_cuda_matmuls'),count:o.synchronized_cuda_matmuls}};
  }
  if (run.provider==='runpod_gpu' && result.runpod_tensor_observation!==undefined) {
    const o=result.runpod_tensor_observation;
    if (run.task==='evaluate' && typeof run.history_entrypoint==='string' && run.history_entrypoint.endsWith('_tensor.py') &&
        result.worker_gpu_observation===undefined && o && Object.keys(o).length===4 &&
        o.run_id===run.run_id && o.plan_fingerprint===fingerprint &&
        typeof o.metrics_sha256==='string' && /^[a-f0-9]{64}$/.test(o.metrics_sha256) &&
        o.metrics_sha256===result.metrics?.sha256 &&
        Number.isSafeInteger(o.synchronized_cuda_matmuls) && o.synchronized_cuda_matmuls>=1 &&
        o.synchronized_cuda_matmuls<=2048)
      return {gpu_observation:{...summary('synchronized_cuda_matmuls'),count:o.synchronized_cuda_matmuls}};
    return {};
  }
  if (run.provider==='runpod_gpu' && result.worker_gpu_observation==='descendant_sm_sample')
    return {gpu_observation:summary('worker_descendant_sm_sample')};
  if (run.provider==='kaggle' && result.kaggle_process_sm_observed===true)
    return {gpu_observation:summary('notebook_process_sm_sample')};
  return {};
}

// A terminal receipt may record failure even when the transport completed.
// Only project codes emitted by the trusted result and release writers.
const runpodFailures=new Map([
  ['completed','OWNER_RUNPOD_EXECUTION_FAILED'],
  ['failed','RUNPOD_FAILED'],
  ['timed_out','RUNPOD_TIMED_OUT']
]);
export function savedFailure(run,result) {
  if (run.provider!=='runpod_gpu' || result?.state!=='failed') return {};
  const terminal=result.provider_terminal_state;
  const code=runpodFailures.get(terminal);
  if (result.execution_kind!=='owner_selected_python' || result.gpu_used!==null ||
      !code || code!==result.failure_code) return {resubmit_allowed:false};
  return {failure_code:code,provider_terminal_state:terminal,resubmit_allowed:false};
}

export function savedStatusSummary(run) {
  if (run.state==='failed') {
    const failure=run.failure_code==='OWNER_RUNPOD_EXECUTION_FAILED'
      ? 'RunPodへの送信は完了しましたが、ワーカーで実験が失敗しました。'
      : run.failure_code==='RUNPOD_TIMED_OUT' ? 'RunPodで制限時間を超え、実験が失敗しました。'
      : '実験の失敗が記録されています。';
    const scope=run.provider==='runpod_gpu'?'計算資源と一時入力の':'資源の';
    const release=run.cleanup_state==='confirmed'?'解放を確認済みです。':'解放は未確認です。';
    return failure+scope+release+'保存記録のみを読み取りました。再送していません。';
  }
  if (run.state==='cancelled') return '中止の記録です。解放状態は別途確認してください。外部サービスへの照会や実行は行っていません。';
  if (run.provider==='runpod_gpu' && run.gpu_observation?.kind==='synchronized_cuda_matmuls')
    return `RunPodの保存記録でCUDA行列積を${run.gpu_observation.count}回確認しました。計算資源と一時入力の`+
      (run.cleanup_state==='confirmed'?'解放を確認済みです。':'解放は未確認です。')+'再実行していません。';
  if (run.machine_evidence==='requested_profile_only') {
    const activity=run.gpu_observation?.kind==='notebook_process_sm_sample'
      ? 'プロセスのGPU使用を一部観測しました。' : '実際のGPU使用は未確認です。';
    const release=run.resource_release_verified===true
      ? '照合時にGPU予約がゼロで、制御用処理の停止も確認済みです。保存データは対象外です。'
      : '資源の解放は未確認です。';
    return 'Kaggleの保存結果です。T4×2は指定した環境です。'+activity+release+'外部照会や再送はしていません。';
  }
  return run.result_available
    ? '保存済みの結果です。GPUの観測範囲と解放状態は別の記録です。外部サービスへの照会や実行は行っていません。'
    : '保存された状態のみです。確定した結果は未保存です。外部サービスへの照会や実行は行っていません。';
}

function fileMetadata(file,maxBytes) {
  return file && typeof file.sha256==='string' && /^[0-9a-f]{64}$/.test(file.sha256) &&
    Number.isSafeInteger(file.size_bytes) && file.size_bytes>0 && file.size_bytes<=maxBytes
    ? {filename:file.filename,size_bytes:file.size_bytes,sha256:file.sha256} : null;
}

// A snapshot is a narrow projection. A digest describes the whole stored
// file, even when string or nested values are omitted from its summary.
export function savedResultDetails(run,result) {
  const details={gpu_used:result.state==='succeeded' && run.provider==='modal' &&
    result.gpu_used===true && result.exit_code===0 ? true : null};
  if (Number.isSafeInteger(result.exit_code)) details.exit_code=result.exit_code;
  const file=result.metrics;
  const meta=fileMetadata(file,8192);
  if (meta?.filename==='metrics.json' && file.values && typeof file.values==='object' && !Array.isArray(file.values)) {
    const entries=Object.entries(file.values);
    if (entries.length>0 && entries.length<=64) {
      const values=entries.filter(([k,v])=>/^[A-Za-z][A-Za-z0-9_.-]{0,63}$/.test(k) &&
        (Number.isFinite(v)||typeof v==='boolean'));
      details.metrics={...meta,values:Object.fromEntries(values),omitted_values:entries.length-values.length};
    }
  }
  const checkpoint=fileMetadata(result.checkpoint,1024**3);
  if (typeof checkpoint?.filename==='string' && /^(checkpoint|step-[0-9]{9}-[a-f0-9]{8})\.pt$/.test(checkpoint.filename))
    details.checkpoint=checkpoint;
  if (run.provider==='runpod_gpu') {
    details.cleanup_scope='runpod_compute_and_staged_inputs';
    details.final_cost_verified=false;
  }
  return details;
}
