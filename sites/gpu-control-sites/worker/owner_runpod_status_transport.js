import { readOwnerRunpodWorkers } from './owner_runpod_workers.js';
import { readOwnerRunpodApiKey } from './runpod_configuration.js';
import { readBoundedResponseBytes } from './http_response_body.js';

/** Verify that the dedicated owner credential can read the exact endpoint
 * before reserving paid preparation. This does not start a worker or job. */
export async function verifyOwnerRunpodEndpointAccess(env, {fetchImpl=fetch,timeoutMs=10000,observeQueue=false,observeWorkers=false}={}) {
  const endpoint=env?.OWNER_RUNPOD_ENDPOINT_ID,key=readOwnerRunpodApiKey(env);
  if (!/^[A-Za-z0-9_-]{4,128}$/.test(endpoint||'') || !key || typeof fetchImpl!=='function' ||
      !Number.isSafeInteger(timeoutMs) || timeoutMs<100 || timeoutMs>30000)
    throw new Error('RUNPOD_OWNER_TRANSPORT_NOT_CONFIGURED');
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),timeoutMs);
  try {
    const response=await fetchImpl(`https://api.runpod.ai/v2/${endpoint}/health`,{
      method:'GET',redirect:'manual',cache:'no-store',headers:{authorization:`Bearer ${key}`,accept:'application/json'},signal:controller.signal});
    if (response.status!==200 || response.redirected) {try {await response.body?.cancel();} catch {} throw new Error('invalid_response');}
    const bytes=await readBoundedResponseBytes(response,{maxBytes:65536,tooLargeCode:'invalid_response',
      missingBodyCode:'invalid_response',cancelDeclaredOversize:true,signal:controller.signal});
    const result=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
    if (!result || typeof result!=='object' || Array.isArray(result) || !result.workers || !result.jobs ||
        typeof result.workers!=='object' || typeof result.jobs!=='object') throw new Error('invalid_response');
    if (observeQueue) {
      const {inQueue,inProgress}=result.jobs;
      const running=result.workers.running;
      if (![inQueue,inProgress,running].every(n=>Number.isSafeInteger(n) && n>=0))
        return {state:'unknown'};
      const fleet=observeWorkers ? await readOwnerRunpodWorkers(env,{fetchImpl,timeoutMs}) : null;
      const busy=inQueue || inProgress || running || fleet?.state==='busy';
      return {state:busy?'busy':fleet?.state==='unknown'?'unknown':'empty',
        queued_jobs:inQueue,active_jobs:inProgress,running_workers:running,
        ...(fleet ? {worker_inventory:fleet} : {})};
    }
    return true;
  } catch {throw new Error('RUNPOD_OWNER_ACCESS_UNVERIFIED');}
  finally {clearTimeout(timer);controller.abort();}
}

/** Read-only status transport for the configured owner endpoint. */
export function createOwnerRunpodStatusReader(env,{fetchImpl=fetch,timeoutMs=30000}={}) {
  const endpoint=env?.OWNER_RUNPOD_ENDPOINT_ID,key=readOwnerRunpodApiKey(env);
  if (!/^[A-Za-z0-9_-]{4,128}$/.test(endpoint||'') || !key || typeof fetchImpl!=='function' ||
      !Number.isSafeInteger(timeoutMs) || timeoutMs<100 || timeoutMs>30000)
    throw new Error('RUNPOD_OWNER_TRANSPORT_NOT_CONFIGURED');
  return async (requestedEndpoint,jobId)=>{
    if (requestedEndpoint!==endpoint || !/^[A-Za-z0-9_-]{4,128}$/.test(jobId||''))
      throw new Error('RUNPOD_OWNER_TRANSPORT_INVALID');
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),timeoutMs);
    try {
      const response=await fetchImpl(`https://api.runpod.ai/v2/${endpoint}/status/${jobId}`,{
        method:'GET',redirect:'manual',cache:'no-store',headers:{authorization:`Bearer ${key}`,accept:'application/json'},signal:controller.signal});
      if (response.status!==200 || response.redirected) {try {await response.body?.cancel();} catch {} throw new Error('invalid_response');}
      const bytes=await readBoundedResponseBytes(response,{maxBytes:65536,tooLargeCode:'invalid_response',
        missingBodyCode:'invalid_response',cancelDeclaredOversize:true,signal:controller.signal});
      const value=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
      if (!value || typeof value!=='object' || Array.isArray(value)) throw new Error('invalid_response');
      return value;
    } catch {throw new Error('RUNPOD_OWNER_STATUS_UNCERTAIN');}
    finally {clearTimeout(timer);}
  };
}

/** Send a cancellation only to the fixed owner endpoint. No automatic retry. */
export function createOwnerRunpodCancelSender(env,{fetchImpl=fetch,timeoutMs=30000}={}) {
  const endpoint=env?.OWNER_RUNPOD_ENDPOINT_ID,key=readOwnerRunpodApiKey(env);
  if (!/^[A-Za-z0-9_-]{4,128}$/.test(endpoint||'') || !key || typeof fetchImpl!=='function' ||
      !Number.isSafeInteger(timeoutMs) || timeoutMs<100 || timeoutMs>30000)
    throw new Error('RUNPOD_OWNER_TRANSPORT_NOT_CONFIGURED');
  return async (requestedEndpoint,jobId)=>{
    if (requestedEndpoint!==endpoint || !/^[A-Za-z0-9_-]{4,128}$/.test(jobId||''))
      throw new Error('RUNPOD_OWNER_TRANSPORT_INVALID');
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),timeoutMs);
    try {
      const response=await fetchImpl(`https://api.runpod.ai/v2/${endpoint}/cancel/${jobId}`,{
        method:'POST',redirect:'manual',headers:{authorization:`Bearer ${key}`,accept:'application/json'},signal:controller.signal});
      if (response.status!==200 || response.redirected) {try {await response.body?.cancel();} catch {} throw new Error('invalid_response');}
      const bytes=await readBoundedResponseBytes(response,{maxBytes:65536,tooLargeCode:'invalid_response',
        missingBodyCode:'invalid_response',cancelDeclaredOversize:true,signal:controller.signal});
      const value=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
      if (!value || typeof value!=='object' || Array.isArray(value)) throw new Error('invalid_response');
      return value;
    } catch {throw new Error('RUNPOD_OWNER_CANCEL_UNCERTAIN');}
    finally {clearTimeout(timer);}
  };
}
