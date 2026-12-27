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
