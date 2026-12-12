import { sha256Hex } from './sha256.js';

/** Internal context for an authenticated adapter, never an MCP-supplied plan.
 * This is read-only; it does not start work, prove isolation, or prove cleanup. */
export async function loadOwnerHfExecutionContext(db, owner, runId, fingerprint) {
  if (typeof owner !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}$/.test(owner) ||
      typeof runId !== 'string' || !/^[a-f0-9]{32}$/.test(runId) ||
      typeof fingerprint !== 'string' || !/^[a-f0-9]{64}$/.test(fingerprint))
    throw new Error('INVALID_ARGUMENTS');
  const row=await db.prepare(`SELECT p.plan_json,p.expires_at,p.dispatch_claimed_at,p.dispatch_rejection,
      a.authorization_id,a.authorization_reference,a.authorization_source,a.authorized_by,a.control_plane_sha,a.decision_record_id,
      a.target_repository,a.target_sha,a.image_digest,a.provider,a.provider_resource_id,
      a.gpu_count,a.runtime_seconds,a.max_cost_microusd,a.authorized_at,a.expires_at AS authorization_expires_at,a.consumed_at
    FROM training_plans p JOIN training_authorizations a ON a.plan_id=p.id AND a.owner_id=p.owner_id AND a.fingerprint=p.fingerprint
    WHERE p.owner_id=? AND p.id=? AND p.fingerprint=?`).bind(owner,runId,fingerprint).first();
  if (!row) throw new Error('RUN_NOT_FOUND');
  let plan;
  try {
    if (typeof row.plan_json !== 'string' || new TextEncoder().encode(row.plan_json).length > 65536 ||
        await sha256Hex(JSON.stringify([owner,row.plan_json])) !== fingerprint) throw new Error();
    plan=JSON.parse(row.plan_json);
  } catch { throw new Error('HF_EXECUTION_BINDING_INVALID'); }
  if (!plan || typeof plan !== 'object' || Array.isArray(plan) || Object.hasOwn(plan,'run_id') ||
      plan.execution_kind !== 'owner_selected_python' || plan.provider !== 'huggingface_space' ||
      plan.manifest?.task !== 'evaluate' || plan.paid_fallback_allowed !== false ||
      plan.provider_max_cost_microusd !== 0 || !Number.isSafeInteger(plan.provider_max_cost_microusd) ||
      typeof plan.repository !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9-]{0,38}\/[A-Za-z0-9_.-]{1,100}$/.test(plan.repository) ||
      ['.','..'].includes(plan.repository.split('/')[1]) ||
      typeof plan.commit !== 'string' || !/^[a-f0-9]{40}$/.test(plan.commit) ||
      typeof plan.control_plane_sha !== 'string' || !/^[a-f0-9]{40}$/.test(plan.control_plane_sha) ||
      typeof plan.image_digest !== 'string' || plan.image_digest.length < 1 || plan.image_digest.length > 256 ||
      typeof plan.provider_resource_id !== 'string' || plan.provider_resource_id.length < 1 || plan.provider_resource_id.length > 256 ||
      plan.gpu_count !== 1 || !Number.isSafeInteger(plan.runtime_seconds) || plan.runtime_seconds < 1 || plan.runtime_seconds > 60 ||
      !Number.isSafeInteger(plan.max_cost_microusd) || plan.max_cost_microusd < 0 || plan.max_cost_microusd > 1000000 ||
      row.dispatch_rejection !== null || !Number.isSafeInteger(row.dispatch_claimed_at) || row.dispatch_claimed_at < 1 ||
      !Number.isSafeInteger(row.expires_at) || row.dispatch_claimed_at >= row.expires_at ||
      !['site_owner_plan_confirmation','chatgpt_mcp_write_confirmation'].includes(row.authorization_source) ||
      typeof row.authorization_id !== 'string' || !/^[a-f0-9]{32}$/.test(row.authorization_id) ||
      typeof row.authorization_reference !== 'string' || !/^[a-f0-9]{64}$/.test(row.authorization_reference) ||
      row.authorized_by !== owner || row.control_plane_sha !== plan.control_plane_sha ||
      row.decision_record_id !== `training-plan:${runId}:${fingerprint}` || row.target_repository !== plan.repository ||
      row.target_sha !== plan.commit || row.image_digest !== plan.image_digest || row.provider !== plan.provider ||
      row.provider_resource_id !== plan.provider_resource_id || row.gpu_count !== plan.gpu_count ||
      row.runtime_seconds !== plan.runtime_seconds || row.max_cost_microusd !== plan.max_cost_microusd ||
      !Number.isSafeInteger(row.authorized_at) || row.authorized_at < 0 || !Number.isSafeInteger(row.authorization_expires_at) ||
      row.authorized_at > row.dispatch_claimed_at || row.consumed_at !== row.dispatch_claimed_at ||
      row.dispatch_claimed_at >= row.authorization_expires_at)
    throw new Error('HF_EXECUTION_BINDING_INVALID');
  return {owner,run_id:runId,plan_fingerprint:fingerprint,saved_plan_json:row.plan_json,
    approved_plan:{...plan,run_id:runId}};
}
