import { runpodEvaluationProfiles } from './owner_runpod_profiles.js';
import {runpodInputLimits} from './owner_runpod_input_limits.js';
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';

// This is an exact, generated input for a single-file evaluation. A missing
// lock, an ordinary comment or a dependency download failure is never empty.
export const NO_WHEELS = '# no additional wheels\n';
export function evaluationManifest(provider, entrypoint, profile) {
  return {schema_version:1, task:'evaluate', entrypoint,
    python_version:provider === 'kaggle' ? '3.13' : '3.12',
    dependencies_lock:'.gpu-control/generated-requirements.lock',
    gpu_profiles:provider === 'runpod_gpu' ? runpodEvaluationProfiles(profile) : ['T4'], outputs:['metrics.json']};
}

export function standaloneCudaManifest(provider, manifest) {
  return (provider === 'runpod_gpu' || provider === 'kaggle') &&
    typeof manifest?.entrypoint === 'string' &&
    canonicalJson(manifest) === canonicalJson(evaluationManifest(provider,manifest.entrypoint,manifest.gpu_profiles?.[0]));
}

// Check both the stage receipt and the approved private overlay, never just
// a zero count. The digest here is for the list of wheels, not the ZIP.
export async function runpodWheelBinding(plan, binding) {
  const {wheelhouse_packages:count,wheelhouse_bytes:size,wheelhouse_sha256:hash}=binding;
  if (!Number.isSafeInteger(count) || !Number.isSafeInteger(size) ||
      typeof hash !== 'string' || !/^[a-f0-9]{64}$/.test(hash)) return false;
  if (plan.experiment_overlay?.lock_text === NO_WHEELS) {
    return plan.provider === 'runpod_gpu' && standaloneCudaManifest(plan.provider,plan.manifest) &&
      plan.lock_sha256 === await sha256Hex(NO_WHEELS) && count === 0 && size === 0 && hash === await sha256Hex('');
  }
  return count >= 1 && count <= 128 && size >= 1 && size <= runpodInputLimits(plan).wheels;
}
