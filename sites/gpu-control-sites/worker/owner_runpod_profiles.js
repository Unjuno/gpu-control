// Select one catalog device before approval. Never reinterpret an old T4/L4
// manifest as consent for a different machine, even within one billing pool.
const names = [
  ['T4', /^(?:NVIDIA )?(?:Tesla )?T4$/i],
  ['L4', /^(?:NVIDIA )?L4$/i],
  ['RTX 3090', /^(?:NVIDIA )?(?:GeForce )?RTX 3090$/i],
  ['RTX A4000', /^(?:NVIDIA )?RTX A4000$/i],
  ['RTX A5000', /^(?:NVIDIA )?RTX A5000$/i],
  ['A40', /^(?:NVIDIA )?A40$/i],
  ['RTX A6000', /^(?:NVIDIA )?RTX A6000$/i],
  ['RTX 4090', /^(?:NVIDIA )?(?:GeForce )?RTX 4090$/i],
];

export function runpodProfileForGpu(id) {
  if (typeof id !== 'string' || id.trim() !== id) return null;
  return names.find(([, pattern]) => pattern.test(id))?.[0] ?? null;
}

export function isRunpodProfile(profile) {
  return names.some(([name]) => name === profile);
}

export function runpodEvaluationProfiles(profile) {
  return isRunpodProfile(profile) && !['T4', 'L4'].includes(profile) ? [profile] : ['T4', 'L4'];
}

export function validRunpodProfiles(profiles) {
  return Array.isArray(profiles) && (profiles.length === 1 && isRunpodProfile(profiles[0]) ||
    profiles.length === 2 && profiles.includes('T4') && profiles.includes('L4'));
}
