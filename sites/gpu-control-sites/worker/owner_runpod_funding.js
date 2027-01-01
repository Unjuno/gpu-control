import {prepaidEvidence,prepaidPlan,PREPAID_SCOPE} from './owner_runpod_prepaid.js';
import {RUNPOD_LARGE_WHEELS} from './owner_runpod_input_limits.js';
import {canonicalJson} from './canonical_json.js';
import {NO_WHEELS,standaloneCudaManifest} from './standalone_evaluation.js';
import {ownerRunpodTtlSeconds, RUNPOD_WORKER_IDLE_TIMEOUT_SECONDS} from './runpod_execution_policy.js';

// Operator-reviewed evidence of an externally enforced, per-job limit. No
// MCP argument, catalog price, worker timeout or hourly rate can supply it.
// A deployment without such evidence can still prepare inspectable estimates.
const money = value => Number.isSafeInteger(value) && value >= 0 && value <= 1_000_000;

export function ownerRunpodFunding(env, plan, now, requestedExposure) {
  const data = env?.OWNER_RUNPOD_COST_EVIDENCE;
  if (typeof data !== 'string' || data.length > 4096 || !Number.isSafeInteger(now) || now < 0 ||
      env.OWNER_RUNPOD_RELEASE_ENABLED !== 'true' || env.OWNER_RUNPOD_CATALOG_DRAFT_ENABLED === 'true' ||
      !plan || plan.provider !== 'runpod_gpu' || !money(plan.max_cost_microusd) ||
      !money(plan.estimated_provider_cost_microusd) || !money(plan.estimated_staging_cost_microusd) ||
      !Number.isSafeInteger(plan.runtime_seconds) || plan.runtime_seconds<120 || plan.runtime_seconds>3000 ||
      plan.estimated_billable_seconds!==ownerRunpodTtlSeconds(plan.runtime_seconds)+RUNPOD_WORKER_IDLE_TIMEOUT_SECONDS ||
      !Number.isSafeInteger(plan.configured_max_hourly_microusd) || plan.configured_max_hourly_microusd<1 ||
      plan.estimated_provider_cost_microusd!==Math.ceil(plan.estimated_billable_seconds*plan.configured_max_hourly_microusd/3600) ||
      plan.staging_max_seconds!==1800 || !Number.isSafeInteger(plan.staging_hourly_microusd) || plan.staging_hourly_microusd<1 ||
      plan.estimated_staging_cost_microusd!==Math.ceil(plan.staging_hourly_microusd * plan.staging_max_seconds/3240)) return null;
  let record;
  try { record = JSON.parse(data); } catch { return null; }
  // The previous worker cannot handle an empty wheelhouse. Evidence for
  // ordinary jobs cannot promote a standalone estimate on that image.
  if (plan.experiment_overlay?.lock_text === NO_WHEELS &&
      (!standaloneCudaManifest('runpod_gpu',plan.manifest) ||
       record?.standalone_cuda_worker_digest !== plan.image_digest)) return null;
  if (record?.scope===PREPAID_SCOPE)
    return prepaidEvidence(record,env,plan,now,requestedExposure);
  if (requestedExposure!==undefined) return null;
  if (record?.scope !== 'provider_enforced_per_job_v1' ||
      typeof record.evidence_sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(record.evidence_sha256) ||
      record.endpoint_id !== env.OWNER_RUNPOD_ENDPOINT_ID || record.endpoint_id !== plan.provider_resource_id ||
      plan.image !== env.OWNER_RUNPOD_WORKER_IMAGE || record.image_digest !== plan.image_digest ||
      record.gpu_profile !== plan.gpu_profile || record.runtime_seconds !== plan.runtime_seconds ||
      record.auto_top_up !== false || record.overage_allowed !== false || record.automatic_retries !== 0 ||
      record.provider_charge_hard_capped !== true || record.prepaid_reserved !== true ||
      !Number.isSafeInteger(record.observed_at) || !Number.isSafeInteger(record.expires_at) ||
      record.observed_at < 0 || record.observed_at > now || record.expires_at <= now ||
      record.expires_at - record.observed_at > 3600 ||
      !Number.isSafeInteger(record.covered_until) || !Number.isSafeInteger(plan.estimated_billable_seconds) ||
      !Number.isSafeInteger(plan.staging_max_seconds) ||
      record.covered_until < record.expires_at + plan.estimated_billable_seconds + plan.staging_max_seconds) return null;
  // Bind a larger private transfer to one compatible image and the
  // existing cost record. A partial/unknown capability invalidates release.
  const extended = Object.hasOwn(record,'large_input_worker_digest') || Object.hasOwn(record,'wheelhouse_limit_bytes');
  if (extended && (record.large_input_worker_digest !== plan.image_digest ||
      record.wheelhouse_limit_bytes !== RUNPOD_LARGE_WHEELS || plan.experiment_overlay?.lock_text === NO_WHEELS))
    return null;
  // These are worst-case amounts after provider-side enforcement, never estimates.
  const {compute_with_startup_idle_microusd:compute, restart_microusd:restart,
    storage_microusd:storage, staging_microusd:staging, control_and_transfer_microusd:control} = record;
  if (![compute,restart,storage,staging,control].every(money) ||
      compute < plan.estimated_provider_cost_microusd || staging !== plan.estimated_staging_cost_microusd ||
      compute + restart + storage + staging + control > plan.max_cost_microusd) return null;
  return {evidence_sha256:record.evidence_sha256, expires_at:record.expires_at, covered_until:record.covered_until,
    ...(extended ? {large_input_worker_digest:plan.image_digest,wheelhouse_limit_bytes:RUNPOD_LARGE_WHEELS} : {}),
    automatic_retries:0, compute_with_startup_idle_microusd:compute, restart_microusd:restart,
    storage_microusd:storage,staging_microusd:staging,control_and_transfer_microusd:control,
    maximum_total_microusd:compute + restart + storage + staging + control};
}

export function matchesRunpodFunding(env, plan, now) {
  if ((!prepaidPlan(plan) && plan?.provider_charge_hard_capped !== true) || !plan.funding || plan.release_bound !== true ||
      plan.price_source !== 'operator_configured_maximum') return false;
  const current = ownerRunpodFunding(env,plan,now,
    prepaidPlan(plan)?plan.funding.maximum_prepaid_exposure_microusd:undefined);
  return current !== null && canonicalJson(current) === canonicalJson(plan.funding);
}
