import { readRunpodApiKey } from '../worker/runpod_configuration.js';
import { readBoundedResponseBytes } from '../worker/http_response_body.js';

/** One attempt only. The trusted dispatcher must first verify the live endpoint
 * and offer and reserve its exact owner-bound plan. Never expose this sender or
 * its input through MCP; the input contains a per-run callback credential.
 */
export function createOwnerRunpodSender(env,{fetchImpl=fetch,timeoutMs=30000}={}) {
  const endpoint=env?.OWNER_RUNPOD_ENDPOINT_ID, image=env?.OWNER_RUNPOD_WORKER_IMAGE;
  const key=readRunpodApiKey(env);
  if (!/^[A-Za-z0-9_-]{4,128}$/.test(endpoint||'') ||
      !/^[a-z0-9][a-z0-9._/-]{0,199}@sha256:[a-f0-9]{64}$/.test(image||'') || !key ||
      typeof fetchImpl!=='function' || !Number.isSafeInteger(timeoutMs) || timeoutMs<100 || timeoutMs>30000)
    throw new Error('RUNPOD_OWNER_TRANSPORT_NOT_CONFIGURED');
  return async (requestedEndpoint,body)=>{
    const input=body?.input, runtime=input?.plan?.runtime_seconds;
    if (requestedEndpoint!==endpoint || !body || Object.keys(body).join(',')!=='input' ||
        input?.plan?.image_digest!==image.slice(image.lastIndexOf('@')+1) ||
        !Number.isSafeInteger(runtime) || runtime<5 || runtime>3000)
      throw new Error('RUNPOD_OWNER_TRANSPORT_INVALID');
    // TTL starts at submission and can erase a result, so allow bounded queue
    // time in addition to the requested execution duration. TTL expiry is not
    // evidence that provider resource cleanup or billing is confirmed.
    const payload={input,policy:{executionTimeout:runtime*1000,ttl:(runtime+300)*1000}};
    const controller=new AbortController(), timer=setTimeout(()=>controller.abort(),timeoutMs);
    try {
      const response=await fetchImpl(`https://api.runpod.ai/v2/${endpoint}/run`,{method:'POST',redirect:'manual',
        headers:{authorization:`Bearer ${key}`,accept:'application/json','content-type':'application/json'},
        body:JSON.stringify(payload),signal:controller.signal});
      if (response.status!==200) {try {await response.body?.cancel();} catch {} throw new Error('RUNPOD_OWNER_SEND_UNCERTAIN');}
      const bytes=await readBoundedResponseBytes(response,{maxBytes:65536,tooLargeCode:'RUNPOD_OWNER_SEND_UNCERTAIN',
        missingBodyCode:'RUNPOD_OWNER_SEND_UNCERTAIN',cancelDeclaredOversize:true,signal:controller.signal});
      const value=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
      if (!value || typeof value!=='object' || Array.isArray(value)) throw new Error('invalid_response');
      return value;
    } catch {throw new Error('RUNPOD_OWNER_SEND_UNCERTAIN');}
    finally {clearTimeout(timer);}
  };
}

/** Provider status is read only from the separately pinned owner endpoint. */
export function createOwnerRunpodStatusReader(env,{fetchImpl=fetch,timeoutMs=30000}={}) {
  const endpoint=env?.OWNER_RUNPOD_ENDPOINT_ID,key=readRunpodApiKey(env);
  if (!/^[A-Za-z0-9_-]{4,128}$/.test(endpoint||'') || !key || typeof fetchImpl!=='function' ||
      !Number.isSafeInteger(timeoutMs) || timeoutMs<100 || timeoutMs>30000)
    throw new Error('RUNPOD_OWNER_TRANSPORT_NOT_CONFIGURED');
  return async (requestedEndpoint,jobId)=>{
    if (requestedEndpoint!==endpoint || !/^[A-Za-z0-9_-]{4,128}$/.test(jobId||''))
      throw new Error('RUNPOD_OWNER_TRANSPORT_INVALID');
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),timeoutMs);
    try {
      const response=await fetchImpl(`https://api.runpod.ai/v2/${endpoint}/status/${jobId}`,{
        method:'GET',redirect:'manual',headers:{authorization:`Bearer ${key}`,accept:'application/json'},signal:controller.signal});
      if (response.status!==200) {try {await response.body?.cancel();} catch {} throw new Error('invalid_response');}
      const bytes=await readBoundedResponseBytes(response,{maxBytes:65536,tooLargeCode:'invalid_response',
        missingBodyCode:'invalid_response',cancelDeclaredOversize:true,signal:controller.signal});
      const value=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
      if (!value || typeof value!=='object' || Array.isArray(value)) throw new Error('invalid_response');
      return value;
    } catch {throw new Error('RUNPOD_OWNER_STATUS_UNCERTAIN');}
    finally {clearTimeout(timer);}
  };
}
