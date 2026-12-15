import { readRunpodReadApiKey } from './runpod_configuration.js';
import { readBoundedResponseBytes } from './http_response_body.js';
import { loadApprovedTrainingPlan } from './training_plan_state.js';
import { verifyOwnerRunpodOffer } from './owner_runpod_offer.js';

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
    return verifyOwnerRunpodOffer({plan,endpoint:configuration,catalog,gpuId:env.OWNER_RUNPOD_GPU_ID,
      gpuPoolId:env.OWNER_RUNPOD_GPU_POOL_ID,now:Math.floor(clock()/1000)});
  } catch {throw new Error('OWNER_RUNPOD_OFFER_UNAVAILABLE');}
  finally {clearTimeout(timer);controller.abort();}
}
