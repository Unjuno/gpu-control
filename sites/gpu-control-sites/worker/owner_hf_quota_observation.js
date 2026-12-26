import {HF_EVALUATOR_DIGEST} from './owner_hf_submit.js';
// Keep HF quota reads from consuming Kaggle's status/cleanup budget. The
// limiter controls request volume only; it is not a provider-side cost cap.
async function reserveOwnerHfQuota(db, now) {
  const value = await db.prepare(`INSERT INTO owner_hf_quota_limits
    (scope, window_started_at, last_checked_at, call_count) VALUES ('workspace', ?, ?, 1)
    ON CONFLICT(scope) DO UPDATE SET
      window_started_at=CASE WHEN owner_hf_quota_limits.window_started_at <= excluded.window_started_at - 86400
        THEN excluded.window_started_at ELSE owner_hf_quota_limits.window_started_at END,
      last_checked_at=excluded.last_checked_at,
      call_count=CASE WHEN owner_hf_quota_limits.window_started_at <= excluded.window_started_at - 86400
        THEN 1 ELSE owner_hf_quota_limits.call_count + 1 END
    WHERE owner_hf_quota_limits.window_started_at <= excluded.window_started_at - 86400
      OR (owner_hf_quota_limits.call_count < 5
        AND owner_hf_quota_limits.last_checked_at <= excluded.last_checked_at - 60)`)
    .bind(now, now).run();
  if (value?.meta?.changes === 1) return null;
  if (value?.meta?.changes !== 0) throw new Error('HF_LIMIT_UNAVAILABLE');
  const row=await db.prepare(`SELECT window_started_at,last_checked_at,call_count
    FROM owner_hf_quota_limits WHERE scope=?`).bind('workspace').first();
  if (!row || ![row.window_started_at,row.last_checked_at,row.call_count].every(Number.isSafeInteger) ||
      row.window_started_at<0 || row.window_started_at>row.last_checked_at || row.last_checked_at>now ||
      row.call_count<1 || row.call_count>5) throw new Error('HF_LIMIT_UNAVAILABLE');
  const reset=row.window_started_at+86400;
  const retry=row.call_count===5 ? reset : Math.min(reset,row.last_checked_at+60);
  if (retry<=now) throw new Error('HF_LIMIT_UNAVAILABLE');
  return retry;
}

// Signed adapter observation only; it never reserves GPU or authorizes a run.
export async function observeOwnerHfQuota(env, owner, runtimeSeconds, delegate, isConfigured) {
  const unknown = {quota_state:'unknown', quota_observation_only:true,
    provider_cost_cap_verified:false, account_identity_verified:false, configured_account_match:false,
    isolation_verified:false, execution_available:false};
  if (env.OWNER_HF_QUOTA_PREFLIGHT_ENABLED !== 'true' || !isConfigured(env) ||
      !Number.isSafeInteger(runtimeSeconds) || runtimeSeconds < 1 || runtimeSeconds > 60) return unknown;
  try {
    const retry=await reserveOwnerHfQuota(env.DB, Math.floor(Date.now() / 1000));
    if (retry!==null) return {...unknown,observation_reason:'HF_LOCAL_OBSERVATION_LIMIT',
      retry_at_unix_seconds:retry,provider_contacted:false};
    const pin=env.OWNER_HF_EXPECTED_SPACE_REVISION;
    const pinned=typeof pin==='string' && /^[0-9a-f]{40}$/.test(pin);
    const response = await delegate(env, owner, 'experiment_capabilities',
      {owner_hf_readiness:{runtime_seconds:runtimeSeconds,...(pinned?{expected_space_revision:pin}:{}),
        ...(pinned && env.OWNER_HF_ADAPTER_COMMIT?{receiver_digest:HF_EVALUATOR_DIGEST}:{})}});
    const value = response?.machine_state?.owner_hf_readiness;
    if (value?.quota_observation_only !== true || value?.execution_available !== false ||
        value?.provider_cost_cap_verified !== false || value?.isolation_verified !== false ||
        !['sufficient','insufficient','unsafe','unknown'].includes(value.quota_state) ||
        typeof value.configured_account_match !== 'boolean' ||
        (value.configured_account_match !== true && value.quota_state !== 'unknown')) return unknown;
    const result={...unknown,quota_state:value.quota_state,configured_account_match:value.configured_account_match};
    if (value.configured_account_match && value.space_access === 'verified' &&
        /^[a-f0-9]{40}$/.test(value.space_revision) && typeof value.space_revision === 'string' &&
        ['RUNNING','SLEEPING','PAUSED','BUILDING','RUNTIME_ERROR','BUILD_ERROR','UNKNOWN'].includes(value.space_stage) &&
        typeof value.zero_gpu_configured === 'boolean') {
      const channel=pinned && value.space_revision===pin && value.space_stage==='RUNNING' &&
        value.zero_gpu_configured && value.quota_state==='sufficient' &&
        ['not_configured','access_denied','route_unavailable','unavailable','unverified_reply',
          'timeout','verified_empty_lookup','receiver_verified','receiver_unverified'].includes(value.receipt_channel)
          ? value.receipt_channel : 'not_checked';
      return {...result,...(pinned?{receipt_channel:channel}:{}),space_access:'verified',space_revision:value.space_revision,
        space_stage:value.space_stage,zero_gpu_configured:value.zero_gpu_configured};
    }
    return result;
  } catch { return unknown; }
}
