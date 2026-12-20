import { RUNPOD_DEFAULT_INITIALIZATION_SECONDS, ownerRunpodTtlSeconds, RUNPOD_WORKER_IDLE_TIMEOUT_SECONDS } from './runpod_execution_policy.js';
import { OWNER_RUNPOD_PREPARATION_SECONDS } from './owner_runpod_plan.js';

/** Validate freshly authenticated RunPod endpoint and catalog responses against
 * the saved owner plan. This does not submit work, prove GPU availability, or
 * guarantee a provider-side dollar cap. Caller must obtain both responses from
 * the fixed RunPod API and bind the plan to the authenticated owner first.
 */
export function verifyOwnerRunpodOffer({plan,endpoint,catalog,gpuId,gpuPoolId,now}) {
  const invalid=()=>{throw new Error('OWNER_RUNPOD_OFFER_UNVERIFIED');};
  if (!plan || plan.provider!=='runpod_gpu' || plan.execution_kind!=='owner_selected_python' ||
      !['T4','L4'].includes(plan.gpu_profile) || plan.gpu_count!==1 ||
      typeof gpuId!=='string' || !(plan.gpu_profile==='T4' ? /^(?:NVIDIA )?(?:Tesla )?T4$/i : /^(?:NVIDIA )?L4$/i).test(gpuId) ||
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
      plan.paid!==true || plan.paid_fallback_allowed!==false || plan.provider_charge_hard_capped!==false) invalid();
  const env=endpoint?.env;
  if (endpoint?.id!==plan.provider_resource_id || endpoint.type!=='QUEUE' || endpoint.image!==plan.image ||
      endpoint.gpu?.count!==1 || !Array.isArray(endpoint.gpu?.pools) || endpoint.gpu.pools.length!==1 ||
      endpoint.gpu.pools[0]!==gpuPoolId || !matchesWorkerBudget(endpoint.workers) ||
      !Number.isSafeInteger(endpoint.timeout) || endpoint.timeout<5000 || endpoint.timeout>30000 ||
      (endpoint.ports !== undefined && (!Array.isArray(endpoint.ports) || endpoint.ports.length)) || !Array.isArray(endpoint.networkVolumes) ||
      endpoint.networkVolumes.length || !Array.isArray(endpoint.mounts?.network) || endpoint.mounts.network.length ||
      !Array.isArray(endpoint.mounts?.global) || endpoint.mounts.global.length ||
      Object.keys(endpoint.mounts).some(key=>!['network','global','external'].includes(key)) ||
      !Array.isArray(endpoint.mounts.external) || endpoint.mounts.external.length ||
      ![null,undefined,''].includes(endpoint.registry) ||
      !['',null,undefined].includes(endpoint.args) ||
      (endpoint.entrypoint !== undefined && (!Array.isArray(endpoint.entrypoint) || endpoint.entrypoint.length)) ||
      (endpoint.cmd !== undefined && (!Array.isArray(endpoint.cmd) || endpoint.cmd.length)) ||
      !env || typeof env!=='object' || Array.isArray(env) ||
      Object.keys(env).sort().join(',')!=='GPU_CONTROL_IMAGE_DIGEST,GPU_CONTROL_OWNER_CALLBACKS_ENABLED' ||
      env.GPU_CONTROL_IMAGE_DIGEST!==plan.image_digest || env.GPU_CONTROL_OWNER_CALLBACKS_ENABLED!=='true') invalid();
  // A queue endpoint selects a pool, not an individual catalog entry. If the
  // catalog lists additional models in that pool, pricing just one of them
  // does not bound what the provider may allocate.
  const entries=Array.isArray(catalog?.gpus) ? catalog.gpus : [];
  if (entries.some(g=>!g || typeof g.id!=='string' || !g.id || !(typeof g.pool==='string' || g.pool===null)) ||
      new Set(entries.map(g=>g.id)).size!==entries.length) invalid();
  const excluded=endpoint.gpu.excludedTypes ?? [];
  if (!Array.isArray(excluded) || excluded.some(id=>typeof id!=='string' || !id) ||
      new Set(excluded).size!==excluded.length) invalid();
  const matches=entries.filter(g=>g.id===gpuId);
  const poolMembers=entries.filter(g=>g.pool===gpuPoolId);
  if (excluded.some(id=>!poolMembers.some(g=>g.id===id))) invalid();
  // A provider pool can gain a new, non-excluded GPU after this read and
  // before allocation. Until the provider enforces an allowlist or a pool
  // cost ceiling, do not promote a shared pool to an exact-GPU offer.
  const eligible=poolMembers.filter(g=>!excluded.includes(g.id));
  const price=matches.length===1 && poolMembers.length===1 && eligible.length===1 && matches[0]===eligible[0]
    ? matches[0]?.price?.serverless : null;
  if (typeof price!=='number' || !Number.isFinite(price) || price<=0 || price>1000) invalid();
  const hourlyMicrousd=Math.ceil(price*1000000);
  const billedSeconds=ownerRunpodTtlSeconds(plan.runtime_seconds)+RUNPOD_WORKER_IDLE_TIMEOUT_SECONDS;
  const estimate=Math.ceil(hourlyMicrousd*billedSeconds/3600);
  if (!Number.isSafeInteger(hourlyMicrousd) || hourlyMicrousd>plan.configured_max_hourly_microusd ||
      !Number.isSafeInteger(estimate) || estimate+plan.estimated_staging_cost_microusd>plan.max_cost_microusd ||
      plan.estimated_billable_seconds!==billedSeconds) invalid();
  return {provider:'runpod_gpu',gpu_profile:plan.gpu_profile,hourly_microusd:hourlyMicrousd,
    estimated_cost_microusd:estimate,observed_at:now,provider_charge_hard_capped:false};
}

// The offer accounts for one cold start. A matching observation is necessary
// but cannot bound restarts, storage or the provider's automatic retries.
export function matchesWorkerBudget(workers) {
  return workers?.min === 0 && workers.max === 1 &&
    workers.idleTimeout === RUNPOD_WORKER_IDLE_TIMEOUT_SECONDS &&
    Number.isSafeInteger(workers.initTimeout) && workers.initTimeout > 0 &&
    workers.initTimeout <= RUNPOD_DEFAULT_INITIALIZATION_SECONDS;
}
