import { sha256Hex } from './sha256.js';

const hash = value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
const exact = (value, keys) => value && typeof value === 'object' && !Array.isArray(value) &&
  Object.keys(value).sort().join(',') === [...keys].sort().join(',');
const utf8 = value => new TextEncoder().encode(value).length;

// Reuse the same run, revision and command limits for validated receipts
// and their read-only history summaries.
export function validTensorObservation(o, run, fingerprint, revision, reportSha) {
  return exact(o,['run_id','plan_fingerprint','report_sha256','space_revision','commands','synchronized_cuda_matmuls']) &&
    o.run_id===run && o.plan_fingerprint===fingerprint && hash(reportSha) && o.report_sha256===reportSha &&
    typeof revision==='string' && /^[a-f0-9]{40}$/.test(revision) && o.space_revision===revision &&
    Number.isSafeInteger(o.commands) && o.commands<=2048 && Number.isSafeInteger(o.synchronized_cuda_matmuls) &&
    o.synchronized_cuda_matmuls>=1 && o.synchronized_cuda_matmuls<o.commands;
}

/** Validate a result received from the authenticated adapter for a saved run.
 * The adapter must independently verify returned file bytes. This function
 * does not establish GPU usage, provider cleanup or provider isolation. */
export async function validateOwnerHfResult(context, receipt) {
  const fields=['owner','run_id','plan_fingerprint','source_commit','report_sha256','result'];
  const observed=Object.hasOwn(receipt??{},'tensor_observation');
  if (observed) fields.push('tensor_observation');
  if (!context || !exact(receipt,fields) || receipt.owner !== context.owner || receipt.run_id !== context.run_id ||
      receipt.plan_fingerprint !== context.plan_fingerprint || receipt.source_commit !== context.approved_plan?.commit ||
      !hash(receipt.report_sha256)) throw new Error('HF_RESULT_INVALID');
  if (observed) {
    const plan=context.approved_plan;
    if (plan?.accelerator!=='ZeroGPU' || plan.gpu_count!==1 ||
        !validTensorObservation(receipt.tensor_observation,context.run_id,context.plan_fingerprint,
          plan.expected_space_revision,receipt.report_sha256)) throw new Error('HF_RESULT_INVALID');
  }
  const result=receipt.result;
  const resultFields=['state','gpu_used','exit_code','checkpoint','metrics','artifacts','output','output_truncated','cleanup'];
  if (!exact(result,resultFields) && !exact(result,[...resultFields,'failure_code'])) throw new Error('HF_RESULT_INVALID');
  if (!['completed_gpu_unverified','failed'].includes(result.state) || result.gpu_used !== null || result.cleanup !== 'unknown' ||
      !(result.exit_code === null || Number.isSafeInteger(result.exit_code) && result.exit_code >= 0 && result.exit_code <= 255) ||
      typeof result.output !== 'string' || utf8(result.output)>8192 || typeof result.output_truncated !== 'boolean' ||
      Object.hasOwn(result,'failure_code') && (typeof result.failure_code !== 'string' || !/^[A-Z][A-Z0-9_]{0,127}$/.test(result.failure_code)))
    throw new Error('HF_RESULT_INVALID');
  if (result.state === 'completed_gpu_unverified' && (result.exit_code !== 0 || Object.hasOwn(result,'failure_code')) ||
      result.state === 'failed' && result.exit_code === 0 && !Object.hasOwn(result,'failure_code'))
    throw new Error('HF_RESULT_INVALID');
  if (result.checkpoint !== null && (!exact(result.checkpoint,['filename','size_bytes','sha256']) ||
      result.checkpoint.filename !== 'checkpoint.pt' || !Number.isSafeInteger(result.checkpoint.size_bytes) ||
      result.checkpoint.size_bytes < 1 || result.checkpoint.size_bytes > 1024 ** 3 || !hash(result.checkpoint.sha256)))
    throw new Error('HF_RESULT_INVALID');
  const metrics=result.metrics;
  if (metrics !== null && (!exact(metrics,['filename','size_bytes','sha256','values']) || metrics.filename !== 'metrics.json' ||
      !Number.isSafeInteger(metrics.size_bytes) || metrics.size_bytes < 1 || metrics.size_bytes > 8192 || !hash(metrics.sha256) ||
      !metrics.values || typeof metrics.values !== 'object' || Array.isArray(metrics.values) ||
      Object.keys(metrics.values).length < 1 || Object.keys(metrics.values).length > 64 ||
      Object.entries(metrics.values).some(([key,value]) => !/^[A-Za-z][A-Za-z0-9_.-]{0,63}$/.test(key) ||
        !(typeof value === 'boolean' || typeof value === 'number' && Number.isFinite(value) ||
          typeof value === 'string' && utf8(value)<=256)))) throw new Error('HF_RESULT_INVALID');
  const outputs=context.approved_plan?.manifest?.outputs;
  if (!Array.isArray(outputs) || outputs.length>16 || new Set(outputs).size!==outputs.length ||
      !outputs.includes('metrics.json') || outputs.some(path => typeof path !== 'string' || path.length>240 ||
        path.split('/').some(part => !part || part==='.' || part==='..' || !/^[A-Za-z0-9_.-]+$/.test(part)) ||
        !(path==='metrics.json' || /(^|\/)(checkpoint|checkpoints)(\/|$)/i.test(path) || path.startsWith('artifacts/'))))
    throw new Error('HF_RESULT_INVALID');
  const declared=outputs.filter(path => path.startsWith('artifacts/'));
  if (result.checkpoint !== null && !outputs.some(path => /(^|\/)(checkpoint|checkpoints)(\/|$)/i.test(path)))
    throw new Error('HF_RESULT_INVALID');
  if (!Array.isArray(result.artifacts) || result.artifacts.length>14) throw new Error('HF_RESULT_INVALID');
  const seen=new Set();
  let artifactBytes=0;
  for (const item of result.artifacts) {
    if (!exact(item,['artifact_id','path','size_bytes','sha256']) || !declared.includes(item.path) || seen.has(item.path) ||
        !hash(item.artifact_id) || item.artifact_id !== await sha256Hex(item.path) || !hash(item.sha256) ||
        !Number.isSafeInteger(item.size_bytes) || item.size_bytes<1 || item.size_bytes>256*1024**2)
      throw new Error('HF_RESULT_INVALID');
    seen.add(item.path);
    artifactBytes+=item.size_bytes;
    if (artifactBytes>512*1024**2) throw new Error('HF_RESULT_INVALID');
  }
  if (result.state === 'completed_gpu_unverified' && (!metrics || seen.size !== declared.length))
    throw new Error('HF_RESULT_INVALID');
  return { ...result, ...(observed ? {hf_tensor_observation:receipt.tensor_observation} : {}), ...(result.state === 'failed' ? {gpu_used:undefined} : {}),
    execution_kind:'owner_selected_python',report_sha256:receipt.report_sha256 };
}
