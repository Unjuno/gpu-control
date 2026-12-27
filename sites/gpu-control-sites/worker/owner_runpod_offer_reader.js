import { runpodProfileForGpu } from './owner_runpod_profiles.js';
import { RUNPOD_DEFAULT_INITIALIZATION_SECONDS } from './runpod_execution_policy.js';
import { readRunpodReadApiKey } from './runpod_configuration.js';
import { readBoundedResponseBytes } from './http_response_body.js';
import { loadApprovedTrainingPlan } from './training_approved_plan.js';
import { inspectOwnerRunpodEndpoint, workerInitializationSeconds, inspectOwnerRunpodPool, matchesWorkerBudget, verifyOwnerRunpodOffer } from './owner_runpod_offer.js';

/** Read-only authenticated preflight for an already claimed owner plan.
 * It never sends a job. It must not be used as a provider-enforced spend cap.
 */
export async function readOwnerRunpodOffer(env,{owner,runId,planFingerprint,fetchImpl=fetch,clock=Date.now,timeoutMs=20000}) {
  const plan=await loadApprovedTrainingPlan(env.DB,owner,runId,planFingerprint);
  return readOwnerRunpodOfferForPlan(env,{plan,fetchImpl,clock,timeoutMs});
}

/** Caller must load and authenticate the exact plan before passing it here. */
export async function readOwnerRunpodOfferForPlan(env,{plan,fetchImpl=fetch,clock=Date.now,timeoutMs=20000}) {
  const endpoint=env?.OWNER_RUNPOD_ENDPOINT_ID,key=readRunpodReadApiKey(env);
  if (!env?.DB || !/^[A-Za-z0-9_-]{4,128}$/.test(endpoint||'') || !key || typeof fetchImpl!=='function' ||
      typeof clock!=='function' || !Number.isSafeInteger(timeoutMs) || timeoutMs<100 || timeoutMs>30000)
    throw new Error('OWNER_RUNPOD_OFFER_UNAVAILABLE');
  if (plan.provider_resource_id!==endpoint || plan.image!==env.OWNER_RUNPOD_WORKER_IMAGE ||
      plan.gpu_profile!==env.OWNER_RUNPOD_GPU_PROFILE) throw new Error('OWNER_RUNPOD_OFFER_UNAVAILABLE');
  try {
    const {configuration,catalog}=await readCatalog(endpoint,key,fetchImpl,timeoutMs);
    // A configured endpoint and GPU profile are mandatory above. Resolve
    // optional catalog names only when neither explicit pin is supplied.
    let gpuId=env.OWNER_RUNPOD_GPU_ID, gpuPoolId=env.OWNER_RUNPOD_GPU_POOL_ID;
    if (gpuId===undefined && gpuPoolId===undefined) {
      const pool=inspectOwnerRunpodPool(configuration,catalog);
      if (!pool || pool.eligibleCount!==1) throw new Error('OWNER_RUNPOD_OFFER_UNAVAILABLE');
      gpuId=pool.gpuId;
      gpuPoolId=pool.poolId;
    }
    const now=Math.floor(clock()/1000);
    // The catalog itself never establishes a monetary cap. Validate an
    // independent bound against the original owner-approved plan first.
    return verifyOwnerRunpodOffer({plan,endpoint:configuration,catalog,gpuId,gpuPoolId,now,env});
  } catch {throw new Error('OWNER_RUNPOD_OFFER_UNAVAILABLE');}
}

async function readCatalog(endpoint,key,fetchImpl,timeoutMs) {
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),timeoutMs);
  async function read(path) {
    const response=await fetchImpl(`https://api.runpod.io${path}`,{method:'GET',redirect:'manual',
      headers:{authorization:`Bearer ${key}`,accept:'application/json'},signal:controller.signal});
    if (response.status!==200) {try {await response.body?.cancel();} catch {} throw new Error('invalid_response');}
    const bytes=await readBoundedResponseBytes(response,{maxBytes:1048576,tooLargeCode:'invalid_response',
      missingBodyCode:'invalid_response',cancelDeclaredOversize:true,signal:controller.signal});
    const value=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
    if (!value || typeof value!=='object' || Array.isArray(value)) throw new Error('invalid_response');
    return value;
  }
  try {
    const [configuration,catalog]=await Promise.all([read(`/v2/serverless/${endpoint}`),read('/v2/catalog/gpus')]);
    return {configuration,catalog};
  } finally {clearTimeout(timer);controller.abort();}
}

// A catalog snapshot cannot authorize dispatch. Never expose provider headers,
// environment variables, arbitrary catalog identifiers or untrusted text.
export async function observeOwnerRunpodPool(env,fetchImpl=fetch) {
  const id=env?.OWNER_RUNPOD_ENDPOINT_ID;
  if (!env?.RUNPOD_READ_API_KEY || !/^[A-Za-z0-9_-]{4,128}$/.test(id||'')) return null;
  const key=readRunpodReadApiKey(env);
  if (!key) return null;
  try {
    const {configuration:e,catalog}=await readCatalog(id,key,fetchImpl,6000);
    if(e.id!==id || e.type!=='QUEUE' || e.gpu?.count!==1 || !Array.isArray(e.gpu.pools) ||
       e.gpu.pools.length!==1 || !Array.isArray(catalog.gpus)) return null;
    const pool=inspectOwnerRunpodPool(e,catalog);
    if (!pool) return null;
    const gpu=pool.gpuId || '';
    const profile=runpodProfileForGpu(gpu);
    const image=typeof e.image==='string' && /^ghcr[.]io\/unjuno\/gpu-control-runpod-owner@sha256:[a-f0-9]{64}$/.test(e.image)
      ? e.image.split('@')[1] : null;
    const pinsMatch=(env.OWNER_RUNPOD_GPU_ID===undefined && env.OWNER_RUNPOD_GPU_POOL_ID===undefined) ||
      (env.OWNER_RUNPOD_GPU_ID===gpu && env.OWNER_RUNPOD_GPU_POOL_ID===pool.poolId);
    const endpointCheck=!image || !pinsMatch || pool.eligibleCount!==1 || !profile || profile!==env.OWNER_RUNPOD_GPU_PROFILE
      ? 'target_mismatch' : inspectOwnerRunpodEndpoint(e,{
        provider_resource_id:id,image:env.OWNER_RUNPOD_WORKER_IMAGE,image_digest:image},pool.poolId);
    return {endpoint_configuration:endpointCheck,observed_at:Math.floor(Date.now()/1000),pool_members:pool.memberCount,eligible_count:pool.eligibleCount,
      worker_budget_matches:matchesWorkerBudget(e.workers),
      initialization_assumption_only:e.workers?.initTimeout === undefined &&
        matchesWorkerBudget({...e.workers,initTimeout:RUNPOD_DEFAULT_INITIALIZATION_SECONDS}),
      initialization_timeout_seconds:workerInitializationSeconds(e.workers),
      initialization_uses_default:e.workers?.initTimeout===null,
      observed_gpu_profile:profile,shared_pool:pool.memberCount>1,
      max_observed_hourly_microusd:pool.hourlyMicrousd,
      owner_image_digest:image,provider_charge_hard_capped:false};
  } catch {return null;}
}
