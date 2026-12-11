import { reserveOwnerKaggleStatus } from './owner_kaggle_receipt.js';

// Signed adapter observation only. This shares the existing bounded workspace
// call budget; it never reserves GPU or proves a provider-side cost cap.
export async function observeOwnerHfQuota(env, owner, runtimeSeconds, delegate, isConfigured) {
  const unknown = {quota_state:'unknown', quota_observation_only:true,
    provider_cost_cap_verified:false, account_identity_verified:false, configured_account_match:false,
    isolation_verified:false, execution_available:false};
  if (env.OWNER_HF_QUOTA_PREFLIGHT_ENABLED !== 'true' || !isConfigured(env) ||
      !Number.isSafeInteger(runtimeSeconds) || runtimeSeconds < 1 || runtimeSeconds > 60) return unknown;
  try {
    await reserveOwnerKaggleStatus(env.DB, Math.floor(Date.now() / 1000));
    const response = await delegate(env, owner, 'experiment_capabilities',
      {owner_hf_readiness:{runtime_seconds:runtimeSeconds}});
    const value = response?.machine_state?.owner_hf_readiness;
    if (value?.quota_observation_only !== true || value?.execution_available !== false ||
        value?.provider_cost_cap_verified !== false || value?.isolation_verified !== false ||
        !['sufficient','insufficient','unsafe','unknown'].includes(value.quota_state) ||
        typeof value.configured_account_match !== 'boolean' ||
        (value.configured_account_match !== true && value.quota_state !== 'unknown')) return unknown;
    return {...unknown,quota_state:value.quota_state,configured_account_match:value.configured_account_match};
  } catch { return unknown; }
}
