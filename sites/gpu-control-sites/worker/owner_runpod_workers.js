import { readRunpodReadApiKey } from './runpod_configuration.js';
import { readBoundedResponseBytes } from './http_response_body.js';

// The health endpoint counts running workers. It can report zero while an
// idle or initializing worker is still present. Use RunPod's independent
// serverless:read inventory. Only validated, aggregate counts leave here.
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
    return {state:workers.length?'busy':'empty',total:workers.length,
      counts:Object.fromEntries(counts.map(k=>[k,summary[k]]))};
  } catch {return {state:'unknown'};}
  finally {clearTimeout(timer);controller.abort();}
}

const names={running:'稼働中',idle:'待機中',initializing:'初期化中',throttled:'GPUの空き待ち',unhealthy:'異常'};
const valid=n=>Number.isSafeInteger(n) && n>=0;
export function describeOwnerRunpodQueue(q) {
  if (![q?.queued_jobs,q?.active_jobs,q?.running_workers].every(valid))
    return ' RunPodのキューを確認できません。';
  const jobs=` RunPodはキュー${q.queued_jobs}件、処理中${q.active_jobs}件、稼働ワーカー${q.running_workers}件。`;
  const fleet=q.worker_inventory;
  if (!valid(fleet?.total) || !counts.every(k=>valid(fleet?.counts?.[k])))
    return jobs+' 全ワーカーの内訳は未確認です。';
  const detail=counts.filter(k=>fleet.counts[k]).map(k=>names[k]+fleet.counts[k]+'件').join('、');
  const inventory=`一覧は計${fleet.total}件${detail?'（'+detail+'）':''}。`;
  return jobs+inventory+(q.state==='empty'?'この時点の件数だけでは個別の解放を証明できません。'
    :'ワーカー一覧とキューがともに空になるまで新規送信は行いません。');
}
