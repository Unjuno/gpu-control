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
    // Check each reported status too. A zero running count must never
    // overrule a running worker, a missing status or a partial inventory.
    const observed=Object.fromEntries(counts.map(k=>[k,0]));
    let current=true;
    for (const worker of workers) {
      const status=worker?.status;
      const key=typeof status==='string'?status.toLowerCase():'';
      if (!counts.includes(key)) return {state:'unknown'};
      observed[key]++;
      if (worker.isStale!==false || payload.endpointVersion==null ||
          worker.version!==payload.endpointVersion) current=false;
    }
    if (counts.some(k=>observed[k]!==summary[k])) return {state:'unknown'};
    return {state:observed.running?'busy':workers.length?'scaled_down':'empty',
      total:workers.length,counts:observed,...(workers.length?{current_version:current}:{})};
  } catch {return {state:'unknown'};}
  finally {clearTimeout(timer);controller.abort();}
}

// https://docs.runpod.io/serverless/workers/overview#worker-states
// Idle is scaled down. During the billed idle timeout the state is Running.
// Unhealthy can be retried, so it cannot close a release here.
export function runpodComputeStopped(q) {
  const f=q?.worker_inventory,c=f?.counts;
  return q?.state==='empty' && q.queued_jobs===0 && q.active_jobs===0 && q.running_workers===0 &&
    (f?.state==='empty' || f?.state==='scaled_down') && counts.every(k=>valid(c?.[k])) &&
    c.running===0 && c.unhealthy===0 && c.idle+c.initializing+c.throttled===f.total;
}

// Quiet compute is only one precondition for a new submission. Idle workers
// must match the current endpoint. Throttled or initializing is not ready.
export function runpodDispatchInventoryClear(q) {
  if (!runpodComputeStopped(q)) return false;
  const f=q.worker_inventory;
  return f.total===0 || (f.total===1 && f.counts.idle===1 && f.current_version===true);
}

// A scaled-down worker may be waiting for stock even when no jobs exist.
// This is a description of a read, never a substitute for the live send gate.
export function runpodCapacityWait(queue) {
  const f=queue?.worker_inventory;
  if (!runpodComputeStopped(queue) || f?.total!==1 || f.current_version!==true) return null;
  if (f.counts.throttled===1) return {reason:'RUNPOD_WAITING_FOR_GPU',summary:
    'RunPodで指定GPUの空きを待っています。ジョブは未送信です。空きが出るまで実行承認は不要です。'};
  if (f.counts.initializing===1) return {reason:'RUNPOD_WORKER_INITIALIZING',summary:
    'RunPodでワーカーを初期化中です。ジョブは未送信です。初期化完了後に同じ条件を確認してください。'};
  return null;
}

const names={running:'稼働中',idle:'停止・起動可能',initializing:'初期化中',throttled:'GPUの空き待ち',unhealthy:'異常'};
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
  const stopped=fleet.state==='scaled_down' && q.running_workers===0 && !fleet.counts.unhealthy
    ?'一覧のワーカーは停止中で、現在のワーカー計算料金は発生していません。':'';
  return jobs+inventory+stopped+(runpodDispatchInventoryClear(q)?'':'現在は新規送信できません。')+
    'この時点の件数だけでは個別の解放を証明できません。';
}
