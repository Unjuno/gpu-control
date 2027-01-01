import { runpodProfileForGpu, isRunpodProfile } from './owner_runpod_profiles.js';
import {prepaidPlan} from './owner_runpod_prepaid.js';
import { RUNPOD_DEFAULT_INITIALIZATION_SECONDS, ownerRunpodTtlSeconds, RUNPOD_WORKER_IDLE_TIMEOUT_SECONDS } from './runpod_execution_policy.js';
import { matchesRunpodRelease, OWNER_RUNPOD_PREPARATION_SECONDS } from './owner_runpod_plan.js';

/** Validate freshly authenticated RunPod endpoint and catalog responses against
 * the saved owner plan. This does not submit work, prove GPU availability, or
 * guarantee a provider-side dollar cap. Caller must obtain both responses from
 * the fixed RunPod API and bind the plan to the authenticated owner first.
 */
export function verifyOwnerRunpodOffer({plan,endpoint,catalog,gpuId,gpuPoolId,now,env}) {
  const invalid=()=>{throw new Error('OWNER_RUNPOD_OFFER_UNVERIFIED');};
  if (!plan || plan.provider!=='runpod_gpu' || plan.execution_kind!=='owner_selected_python' ||
      !isRunpodProfile(plan.gpu_profile) || plan.gpu_count!==1 ||
      runpodProfileForGpu(gpuId)!==plan.gpu_profile ||
      !/^[A-Z0-9_]{3,64}$/.test(gpuPoolId||'') || !/^[A-Za-z0-9_-]{4,128}$/.test(plan.provider_resource_id||'') ||
      !/^[a-z0-9][a-z0-9._/-]{0,199}@sha256:[a-f0-9]{64}$/.test(plan.image||'') ||
      plan.image_digest!==plan.image.slice(plan.image.lastIndexOf('@')+1) ||
      !Number.isSafeInteger(now) || now<0 || !Number.isSafeInteger(plan.quote_expires_at) || plan.quote_expires_at<=now ||
      !Number.isSafeInteger(plan.runtime_seconds) || plan.runtime_seconds<120 || plan.runtime_seconds>3000 ||
      !Number.isSafeInteger(plan.max_cost_microusd) || plan.max_cost_microusd<1 || plan.max_cost_microusd>1000000 ||
      !Number.isSafeInteger(plan.configured_max_hourly_microusd) || plan.configured_max_hourly_microusd<1 ||
      !/^im-[A-Za-z0-9]{8,128}$/.test(plan.staging_image_id||'') ||
      !Number.isSafeInteger(plan.staging_hourly_microusd) || plan.staging_hourly_microusd<1 ||
      plan.staging_hourly_microusd>1000000000 || plan.staging_max_seconds!==OWNER_RUNPOD_PREPARATION_SECONDS ||
      !Number.isSafeInteger(plan.staging_quote_expires_at) || plan.staging_quote_expires_at<=now ||
      !Number.isSafeInteger(plan.estimated_staging_cost_microusd) ||
      plan.estimated_staging_cost_microusd!==Math.ceil(plan.staging_hourly_microusd*OWNER_RUNPOD_PREPARATION_SECONDS/3240) ||
      plan.paid!==true || plan.paid_fallback_allowed!==false ||
      ((plan.provider_charge_hard_capped!==false || plan.release_bound===true || Object.hasOwn(plan,'funding')) && !matchesRunpodRelease(env,plan,now))) invalid();
  if (inspectOwnerRunpodEndpoint(endpoint,plan,gpuPoolId)!=='matched') invalid();
  const pool=inspectOwnerRunpodPool(endpoint,catalog);
  if (!pool || pool.eligibleCount!==1 || pool.gpuId!==gpuId) invalid();
  const hourlyMicrousd=pool.hourlyMicrousd;
  const billedSeconds=ownerRunpodTtlSeconds(plan.runtime_seconds)+RUNPOD_WORKER_IDLE_TIMEOUT_SECONDS;
  const estimate=Math.ceil(hourlyMicrousd*billedSeconds/3600);
  if (!Number.isSafeInteger(hourlyMicrousd) || hourlyMicrousd>plan.configured_max_hourly_microusd ||
      !Number.isSafeInteger(estimate) || estimate+plan.estimated_staging_cost_microusd>plan.max_cost_microusd ||
      plan.estimated_billable_seconds!==billedSeconds) invalid();
  return {provider:'runpod_gpu',gpu_profile:plan.gpu_profile,hourly_microusd:hourlyMicrousd,
    estimated_cost_microusd:estimate,observed_at:now,provider_charge_hard_capped:plan.provider_charge_hard_capped,
    ...(prepaidPlan(plan) ? {funding_scope:plan.funding.scope,
      maximum_prepaid_exposure_microusd:plan.funding.maximum_prepaid_exposure_microusd} : {}),
    ...(plan.provider_charge_hard_capped || prepaidPlan(plan) ? {evidence_sha256:plan.funding.evidence_sha256,
      expires_at:Math.min(plan.funding.expires_at,plan.quote_expires_at,plan.staging_quote_expires_at)} : {})};
}

// The offer accounts for one cold start. A matching observation is necessary
// but cannot bound restarts, storage or the provider's automatic retries.
// RunPod GET /v2/serverless/{id}: explicit null inherits the platform
// default. Missing fields provide no evidence of that setting.
// https://docs.runpod.io/serverless/endpoints/endpoint-configurations
export function workerInitializationSeconds(workers) {
  if (!workers || !Object.hasOwn(workers,'initTimeout')) return null;
  const seconds=workers.initTimeout;
  if (seconds===null) return RUNPOD_DEFAULT_INITIALIZATION_SECONDS;
  return Number.isSafeInteger(seconds) && seconds>=60 && seconds<=14400 ? seconds : null;
}

export function matchesWorkerBudget(workers) {
  const seconds=workerInitializationSeconds(workers);
  return workers?.min === 0 && workers.max === 1 &&
    workers.idleTimeout === RUNPOD_WORKER_IDLE_TIMEOUT_SECONDS &&
    seconds!==null && seconds <= RUNPOD_DEFAULT_INITIALIZATION_SECONDS;
}

// Excluded devices are not placement candidates. Price every member anyway:
// a new eligible device, missing price or ambiguous identity invalidates the
// next check. The worker independently checks the physical GPU before use.
export function inspectOwnerRunpodPool(endpoint,catalog) {
  const gpu=endpoint?.gpu;
  if (gpu?.count!==1 || !Array.isArray(gpu.pools) || gpu.pools.length!==1 ||
      typeof gpu.pools[0]!=='string' || !/^[A-Z0-9_]{3,64}$/.test(gpu.pools[0])) return null;
  const poolId=gpu.pools[0], excluded=gpu.excludedTypes??[], entries=catalog?.gpus;
  if (!Array.isArray(entries) || entries.some(g=>typeof g?.id!=='string' || !g.id ||
      !(typeof g.pool==='string' || g.pool===null)) ||
      new Set(entries.map(g=>g.id)).size!==entries.length ||
      !Array.isArray(excluded) || new Set(excluded).size!==excluded.length) return null;
  const members=entries.filter(g=>g.pool===poolId);
  if (excluded.some(id=>!members.some(g=>g.id===id))) return null;
  const eligible=members.filter(g=>!excluded.includes(g.id));
  const prices=members.map(g=>g.price?.serverless);
  if (!eligible.length || prices.some(p=>!Number.isFinite(p)||p<=0||p>1000)) return null;
  return {poolId,memberCount:members.length,eligibleCount:eligible.length,
    gpuId:eligible.length===1 ? eligible[0].id : null,
    hourlyMicrousd:Math.ceil(Math.max(...prices)*1e6)};
}

// Only fixed categories may leave the worker. Never echo provider configuration.
// Preview and dispatch inspect the same endpoint rules. Dispatch re-reads them.
export function inspectOwnerRunpodEndpoint(endpoint,plan,gpuPoolId) {
  const env=endpoint?.env;
  if (endpoint?.id!==plan.provider_resource_id || endpoint.type!=='QUEUE' || endpoint.image!==plan.image ||
      endpoint.gpu?.count!==1 || !Array.isArray(endpoint.gpu?.pools) || endpoint.gpu.pools.length!==1 ||
      endpoint.gpu.pools[0]!==gpuPoolId) return 'target_mismatch';
  if (!matchesWorkerBudget(endpoint.workers)) return 'worker_budget';
  if (!Number.isSafeInteger(endpoint.timeout) || endpoint.timeout<5000 || endpoint.timeout>30000) return 'execution_timeout';
  if (
      (endpoint.ports !== undefined && (!Array.isArray(endpoint.ports) || endpoint.ports.length)) || !Array.isArray(endpoint.networkVolumes) ||
      endpoint.networkVolumes.length || !Array.isArray(endpoint.mounts?.network) || endpoint.mounts.network.length ||
      !Array.isArray(endpoint.mounts?.global) || endpoint.mounts.global.length ||
      Object.keys(endpoint.mounts).some(key=>!['network','global','external'].includes(key)) ||
      !Array.isArray(endpoint.mounts.external) || endpoint.mounts.external.length ||
      ![null,undefined,''].includes(endpoint.registry)) return 'storage_or_ports';
  if (
      !['',null,undefined].includes(endpoint.args) ||
      (endpoint.entrypoint !== undefined && (!Array.isArray(endpoint.entrypoint) || endpoint.entrypoint.length)) ||
      (endpoint.cmd !== undefined && (!Array.isArray(endpoint.cmd) || endpoint.cmd.length))) return 'startup_command';
  if (
      !env || typeof env!=='object' || Array.isArray(env) ||
      Object.keys(env).sort().join(',')!=='GPU_CONTROL_IMAGE_DIGEST,GPU_CONTROL_OWNER_CALLBACKS_ENABLED' ||
      env.GPU_CONTROL_IMAGE_DIGEST!==plan.image_digest || env.GPU_CONTROL_OWNER_CALLBACKS_ENABLED!=='true') return 'worker_environment';
  return 'matched';
}
