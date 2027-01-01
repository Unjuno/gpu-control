import {sha256Hex} from './sha256.js';

// Only for exact, owner-confirmed v2 submits. Not exported as an MCP operation.
// Claim once *before* contacting the adapter. Duplicate or interrupted checks
// must not grant another call. No provider lease or GPU claim is created here.
export async function reserveHfSubmitPreflight(db, owner, run, fp, json, now) {
  if (!Number.isSafeInteger(now) || now<86400 || await sha256Hex(JSON.stringify([owner,json]))!==fp)
    throw new Error('INVALID_ARGUMENTS');
  const start=now-86400;
  const outcome=await db.prepare(`INSERT INTO owner_hf_submit_preflights(plan_id,checked_at)
    SELECT p.id,? FROM training_plans p
    WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND p.plan_json=?
      AND p.dispatch_claimed_at IS NULL AND p.dispatch_rejection IS NULL AND p.expires_at>?
      AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL
      AND json_extract(p.plan_json,'$.provider')='huggingface_space'
      AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
      AND json_extract(p.plan_json,'$.manifest.task')='evaluate'
      AND json_extract(p.plan_json,'$.control_reservation_microusd')=100000
      AND NOT EXISTS(SELECT 1 FROM owner_hf_submit_preflights WHERE checked_at>?)
      AND (SELECT count(*) FROM owner_hf_submit_preflights WHERE checked_at>?)<5
    ON CONFLICT(plan_id) DO NOTHING`).bind(now,run,owner,fp,json,now+120,now-60,start).run();
  if (outcome?.meta?.changes===1) return null;
  if (outcome?.meta?.changes!==0) throw new Error('HF_PREFLIGHT_UNAVAILABLE');
  return await hfPreflightLimit(db,run,now) || {unavailable:true};
}

export async function hfPreflightLimit(db,run,now) {
  const retry=await db.prepare(`SELECT
    EXISTS(SELECT 1 FROM owner_hf_submit_preflights WHERE plan_id=?) AS used,
    max(coalesce(max(checked_at),0)+60,coalesce(
      (SELECT checked_at FROM owner_hf_submit_preflights ORDER BY checked_at DESC LIMIT 1 OFFSET 4),0)+86400) AS retry
    FROM owner_hf_submit_preflights`).bind(run).first();
  if (retry?.used!==0 || !Number.isSafeInteger(retry.retry)) return {unavailable:true};
  return retry.retry>now ? {retry_at_unix_seconds:retry.retry} : null;
}

// Null is a new request without a plan. Read only the global pacing
// window. This does not consume a preflight or check live ZeroGPU quota.
export async function newHfRequestHint(db,now) {
  try {
    const limit=await hfPreflightLimit(db,null,now);
    if (!limit) return {};
    const retry=limit.retry_at_unix_seconds;
    if (Number.isSafeInteger(retry) && retry>now && retry<=now+86400) return {
      execution_available:false,blocking_reason:'HF_SUBMIT_PREFLIGHT_LIMIT',
      retry_at_unix_seconds:retry,next_actions:['training_list'],
      owner_action:'GPU Controlの実行前確認の回数制限です。'+new Date(retry*1000).toISOString()+
        '以降に空きを確認できます。ZeroGPU自体の残量は未確認です。新規計画や再送は不要です。',
    };
  } catch { /* Do not suggest preparing when the ledger cannot be read. */ }
  return {execution_available:false,blocking_reason:'HF_SUBMIT_PREFLIGHT_UNAVAILABLE',
    next_actions:['training_list'],owner_action:'GPU Controlの実行前確認の履歴を読めません。新規計画や再送はしないでください。'};
}

export async function hfPreflightBlocker(db,run,now,expires) {
  try {
    const limit=await hfPreflightLimit(db,run,now);
    if (!limit && expires>now+120) return null;
    if (limit?.retry_at_unix_seconds) return {reason:'HF_SUBMIT_PREFLIGHT_LIMIT',
      details:limit,summary:'次に実行前確認できるのは '+new Date(limit.retry_at_unix_seconds*1000).toISOString()+
        ' です。実行前に計画の期限を確認してください。'};
  } catch { /* Missing migration never enables dispatch. */ }
  return {reason:'HF_SUBMIT_PREFLIGHT_UNAVAILABLE',details:{},summary:
    'この計画の実行前確認は使用済みか、期限または設定を確認できません。再送しないでください。'};
}

// Decode the same signed evidence for an optional preview or the mandatory
// exact-plan check inside a verified adapter release.
export function parseHfObservation(response,pin,pinned=true,unknown={quota_state:'unknown'}) {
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
}
