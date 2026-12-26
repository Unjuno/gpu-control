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

// Only accept the fixed adapter's sealed, pre-delivery outcome. Never infer a
// rejection from a timeout or empty lookup. Keep the control budget reserved:
// staging consumed resources even when the Space was never called.
export async function recordUnsentHfEvaluation(db, context, receipt, now) {
  const {owner,run_id:run,plan_fingerprint:fp,saved_plan_json:json,approved_plan:plan}=context;
  if (receipt?.state!=='not_sent' || receipt.run_id!==run || receipt.plan_fingerprint!==fp ||
      Object.keys(receipt).length!==4 || !Number.isSafeInteger(now) || now<=0 ||
      !['HF_SOURCE_PREPARATION_FAILED','HF_EXPIRED_BEFORE_SEND'].includes(receipt.reason) ||
      plan?.control_reservation_microusd!==100000 || plan.provider!=='huggingface_space' ||
      plan.accelerator!=='ZeroGPU' || plan.manifest?.task!=='evaluate' ||
      plan.provider_resource_id!=='gpu-control-provider-adapter/owner_hf_evaluation') return false;
  const closed=await db.prepare(`UPDATE training_plans SET dispatch_rejection=?
    WHERE id=? AND owner_id=? AND fingerprint=? AND plan_json=?
      AND dispatch_claimed_at IS NOT NULL AND dispatch_claimed_at<=?
      AND dispatch_rejection IS NULL AND cleanup_confirmed_at IS NULL AND cancelled_at IS NULL
      AND provider_result_json IS NULL AND provider_observation_json IS NULL
      AND (?='HF_SOURCE_PREPARATION_FAILED' OR expires_at<=?)
      AND NOT EXISTS(SELECT 1 FROM owner_hf_execution_claims c WHERE c.plan_id=training_plans.id)
      AND EXISTS(SELECT 1 FROM training_authorizations a WHERE a.plan_id=training_plans.id
        AND a.owner_id=training_plans.owner_id AND a.fingerprint=training_plans.fingerprint
        AND a.provider='huggingface_space' AND a.consumed_at=training_plans.dispatch_claimed_at)
      AND EXISTS(SELECT 1 FROM modal_compute_budget_reservations r WHERE r.run_id=training_plans.id
        AND r.source='owner_selected_training' AND r.plan_fingerprint=training_plans.fingerprint
        AND r.reserved_microusd=?)`)
    .bind(receipt.reason,run,owner,fp,json,now,receipt.reason,now-300,plan.control_reservation_microusd).run();
  return closed?.meta?.changes===1;
}

// Internal second fence for a trusted receiver. The caller must authenticate
// the adapter and verify live isolation, quota and admission separately.
// Neither a status read nor a repeated claim authorizes execution.
export async function claimOwnerHfExecution(db, owner, runId, fingerprint, revision, now) {
  if (typeof revision !== 'string' || !/^[a-f0-9]{40}$/.test(revision) ||
      !Number.isSafeInteger(now) || now < 1) return false;
  const context=await loadOwnerHfExecutionContext(db,owner,runId,fingerprint);
  const plan=context.approved_plan;
  if (plan.expected_space_revision !== revision || plan.accelerator !== 'ZeroGPU' ||
      plan.max_cost_microusd !== 0 || !/^hf-python-sha256:[a-f0-9]{64}$/.test(plan.image_digest) ||
      plan.provider_resource_id !== 'gpu-control-provider-adapter/owner_hf_evaluation') return false;
  const result=await db.prepare(`INSERT INTO owner_hf_execution_claims
    (plan_id,owner_id,fingerprint,space_revision,claimed_at)
    SELECT p.id,p.owner_id,p.fingerprint,?,? FROM training_plans p
    JOIN training_authorizations a ON a.plan_id=p.id AND a.owner_id=p.owner_id AND a.fingerprint=p.fingerprint
    WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND p.plan_json=?
      AND p.dispatch_claimed_at<=? AND p.dispatch_rejection IS NULL AND p.expires_at>?
      AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL
      AND p.provider_result_json IS NULL AND p.cleanup_confirmed_at IS NULL
      AND a.consumed_at=p.dispatch_claimed_at AND a.expires_at>? AND a.authorized_by=p.owner_id
      AND a.provider='huggingface_space' AND a.max_cost_microusd=0 AND a.image_digest=?
      AND a.authorized_at<=a.consumed_at AND a.authorization_id IS NOT NULL
      AND a.authorization_reference IS NOT NULL AND a.authorization_source IN
        ('site_owner_plan_confirmation','chatgpt_mcp_write_confirmation')
      AND a.decision_record_id='training-plan:'||p.id||':'||p.fingerprint
      AND a.control_plane_sha=? AND a.target_repository=? AND a.target_sha=?
      AND a.provider_resource_id=? AND a.runtime_seconds=? AND a.gpu_count=1
      AND (json_type(p.plan_json,'$.control_reservation_microusd') IS NULL OR
        EXISTS (SELECT 1 FROM modal_compute_budget_reservations r
          WHERE r.run_id=p.id AND r.source='owner_selected_training' AND r.plan_fingerprint=p.fingerprint
            AND r.reserved_microusd=json_extract(p.plan_json,'$.control_reservation_microusd')
            AND r.reserved_microusd>0))
      AND EXISTS (SELECT 1 FROM provider_free_policies f WHERE f.provider='huggingface_space'
        AND f.max_cost_microusd=0 AND f.paid_fallback_allowed=0)
    ON CONFLICT(plan_id) DO NOTHING`).bind(revision,now,runId,owner,fingerprint,
      context.saved_plan_json,now,now,now,plan.image_digest,plan.control_plane_sha,
      plan.repository,plan.commit,plan.provider_resource_id,plan.runtime_seconds).run();
  return result?.meta?.changes===1;
}
