import { readRunpodReadApiKey } from './runpod_configuration.js';
import { readBoundedResponseBytes } from './http_response_body.js';

// The health endpoint counts running workers. It can report zero while an
// idle or initializing worker is still present. Use RunPod's independent
// serverless:read inventory. No worker fields, IDs or secrets leave here.
const counts=['running','idle','initializing','throttled','unhealthy'];
export async function readOwnerRunpodWorkers(env,{fetchImpl=fetch,timeoutMs=10000}={}) {
  const id=env?.OWNER_RUNPOD_ENDPOINT_ID,key=readRunpodReadApiKey(env);
  if (!/^[A-Za-z0-9_-]{4,128}$/.test(id||'') || !key || typeof fetchImpl!=='function' ||
      !Number.isSafeInteger(timeoutMs) || timeoutMs<100 || timeoutMs>30000) return {state:'unknown'};
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),timeoutMs);
  try {
    const response=await fetchImpl(`https://api.runpod.io/v2/serverless/${id}/workers`,{
      method:'GET',redirect:'manual',cache:'no-store',signal:controller.signal,
      headers:{authorization:`Bearer ${key}`,accept:'application/json'}});
    if (response.status!==200 || response.redirected) {
      try {await response.body?.cancel();} catch {}
      return {state:'unknown'};
    }
    const bytes=await readBoundedResponseBytes(response,{maxBytes:131072,tooLargeCode:'invalid_response',
      missingBodyCode:'invalid_response',cancelDeclaredOversize:true,signal:controller.signal});
    const payload=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
    const {workers,summary}=payload;
    if (!Array.isArray(workers) || !summary || Array.isArray(summary) ||
        Object.keys(payload).some(k=>!['workers','summary','endpointVersion'].includes(k)) ||
        (payload.endpointVersion!=null && (!Number.isSafeInteger(payload.endpointVersion) || payload.endpointVersion<0)) ||
        Object.keys(summary).some(k=>!counts.includes(k) && k!=='total') ||
        counts.some(k=>!Number.isSafeInteger(summary[k]) || summary[k]<0) ||
        summary.total!==workers.length || counts.reduce((n,k)=>n+summary[k],0)!==workers.length)
      return {state:'unknown'};
    return {state:workers.length?'busy':'empty',total:workers.length};
  } catch {return {state:'unknown'};}
  finally {clearTimeout(timer);controller.abort();}
}
