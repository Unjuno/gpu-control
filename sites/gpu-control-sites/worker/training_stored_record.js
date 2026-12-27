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
  if (run.provider==='runpod_gpu' && result.worker_gpu_observation==='descendant_sm_sample')
    return {gpu_observation:summary('worker_descendant_sm_sample')};
  if (run.provider==='kaggle' && result.kaggle_process_sm_observed===true)
    return {gpu_observation:summary('notebook_process_sm_sample')};
  return {};
}
