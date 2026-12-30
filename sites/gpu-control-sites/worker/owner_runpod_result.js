import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';
import { getOwnerRunpodArtifactChunk } from './run_artifacts.js';
import { NO_WHEELS, standaloneCudaManifest } from './standalone_evaluation.js';

const hash=value=>typeof value==='string' && /^[a-f0-9]{64}$/.test(value);
const pathValid=value=>typeof value==='string' && value.length>0 && value.length<=240 &&
  value.split('/').every(part=>part && part!=='.' && part!=='..' && /^[A-Za-z0-9_.-]+$/.test(part));
const exact=(value,keys)=>value && typeof value==='object' && !Array.isArray(value) &&
  Object.keys(value).sort().join(',')===[...keys].sort().join(',');

/** Validate a trusted-transport provider response and owner-bound R2 receipts.
 * GPU use and provider cleanup remain unverified. No user code is executed.
 */
export async function verifyOwnerRunpodResult(env,{owner,runId,planFingerprint,job}) {
  if (!env?.DB || typeof owner!=='string' || !owner || owner.length>256 || !/^[a-f0-9]{32}$/.test(runId||'') ||
      !hash(planFingerprint) || !job || job.status!=='COMPLETED' || !/^[A-Za-z0-9_-]{4,128}$/.test(job.id||''))
    throw new Error('OWNER_RUNPOD_RESULT_INVALID');
  const row=await env.DB.prepare(`SELECT p.plan_json,c.worker_fingerprint,c.owner_binding_sha256
    FROM training_plans p JOIN owner_runpod_execution_claims c ON c.plan_id=p.id AND c.owner_id=p.owner_id
      AND c.plan_fingerprint=p.fingerprint JOIN owner_runpod_submissions s ON s.plan_id=p.id
      AND s.owner_id=p.owner_id AND s.plan_fingerprint=p.fingerprint AND s.worker_fingerprint=c.worker_fingerprint
    WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND p.dispatch_claimed_at IS NOT NULL
      AND c.claimed_at IS NOT NULL AND s.state='accepted' AND s.provider_job_id=?`)
    .bind(runId,owner,planFingerprint,job.id).first();
  if (!row || typeof row.plan_json!=='string' || new TextEncoder().encode(row.plan_json).length>65536 ||
      await sha256Hex(JSON.stringify([owner,row.plan_json]))!==planFingerprint ||
      row.owner_binding_sha256!==await sha256Hex(owner) || !hash(row.worker_fingerprint))
    throw new Error('OWNER_RUNPOD_RESULT_INVALID');
  let plan;try {plan=JSON.parse(row.plan_json);} catch {throw new Error('OWNER_RUNPOD_RESULT_INVALID');}
  const wire=job.output,fields=['state','run_id','plan_fingerprint','exit_code','gpu_used','cleanup',
    'artifacts','metrics','output','output_truncated','artifact_transport'];
  // COMPLETED is transport-level. The deployed worker emits this exact
  // envelope on an internal exception, without a result fingerprint.
  if (plan.provider==='runpod_gpu' && plan.execution_kind==='owner_selected_python' &&
      exact(wire,['state','reason','gpu_used','cleanup']) && wire.state==='failed' &&
      wire.reason==='OWNER_RUNPOD_EXECUTION_FAILED' && wire.gpu_used===null && wire.cleanup==='unknown') {
    return {state:'failed',execution_kind:'owner_selected_python',provider_terminal_state:'completed',
      failure_code:'OWNER_RUNPOD_EXECUTION_FAILED',gpu_used:null,artifacts:[]};
  }
  const sampled=wire?.worker_gpu_observation==='descendant_sm_sample';
  if (sampled) fields.push('worker_gpu_observation');
  const tensor=Object.hasOwn(wire ?? {},'synchronized_cuda_matmuls');
  if (tensor) {
    const count=wire.synchronized_cuda_matmuls;
    // Only an authenticated, claimed, pinned standalone broker run can supply
    // this field. Never take evidence from stdout, model metrics or a sample.
    if (sampled || wire.output!=='' || wire.output_truncated!==false ||
        !Number.isSafeInteger(count) || count<1 || count>2048 ||
        plan.experiment_overlay?.lock_text!==NO_WHEELS || plan.lock_sha256!==await sha256Hex(NO_WHEELS) ||
        !standaloneCudaManifest(plan.provider,plan.manifest) || !plan.manifest.entrypoint.endsWith('_tensor.py'))
      throw new Error('OWNER_RUNPOD_RESULT_INVALID');
    fields.push('synchronized_cuda_matmuls');
  }
  const outputs=plan?.manifest?.outputs;
  if (plan.provider!=='runpod_gpu' || plan.execution_kind!=='owner_selected_python' ||
      !Array.isArray(outputs) || outputs.length<1 || outputs.length>16 || !outputs.includes('metrics.json') ||
      outputs.some(path=>!pathValid(path)) || !exact(wire,fields) || wire.state!=='completed_gpu_unverified' ||
      wire.run_id!==runId || wire.plan_fingerprint!==row.worker_fingerprint || wire.exit_code!==0 ||
      wire.gpu_used!==null || wire.cleanup!=='unknown' || wire.artifact_transport!=='owner_store' ||
      typeof wire.output!=='string' || new TextEncoder().encode(wire.output).length>65536 ||
      typeof wire.output_truncated!=='boolean' || !Array.isArray(wire.artifacts) ||
      wire.artifacts.length<1 || wire.artifacts.length>16) throw new Error('OWNER_RUNPOD_RESULT_INVALID');
  const query=await env.DB.prepare(`SELECT artifact_id,path,sha256,size_bytes,state FROM owner_runpod_artifacts
    WHERE plan_id=? AND owner_id=? AND plan_fingerprint=? LIMIT 17`)
    .bind(runId,owner,planFingerprint).all();
  const receipts=query?.results;
  if (!Array.isArray(receipts) || receipts.length!==wire.artifacts.length || receipts.length>16 ||
      receipts.some(item=>item.state!=='ready'))
    throw new Error('OWNER_RUNPOD_RESULT_INVALID');
  const seen=new Set();let total=0;
  for (const item of wire.artifacts) {
    if (!exact(item,['artifact_id','path','size_bytes','sha256']) || !pathValid(item.path) || seen.has(item.path) ||
        !outputs.some(path=>item.path===path || item.path.startsWith(path+'/')) || !hash(item.artifact_id) ||
        item.artifact_id!==await sha256Hex(item.path) || !hash(item.sha256) || !Number.isSafeInteger(item.size_bytes) ||
        item.size_bytes<1 || item.size_bytes>1024**3) throw new Error('OWNER_RUNPOD_RESULT_INVALID');
    total+=item.size_bytes;if (total>2*1024**3) throw new Error('OWNER_RUNPOD_RESULT_INVALID');
    const found=receipts.filter(r=>r.path===item.path && r.artifact_id===item.artifact_id &&
      r.sha256===item.sha256 && r.size_bytes===item.size_bytes);
    if (found.length!==1) throw new Error('OWNER_RUNPOD_RESULT_INVALID');
    seen.add(item.path);
  }
  if (outputs.some(path=>!wire.artifacts.some(item=>item.path===path || item.path.startsWith(path+'/'))))
    throw new Error('OWNER_RUNPOD_RESULT_INVALID');
  const metric=wire.artifacts.find(item=>item.path==='metrics.json');
  if (!metric || metric.size_bytes>8192 || !wire.metrics || typeof wire.metrics!=='object' || Array.isArray(wire.metrics) ||
      Object.keys(wire.metrics).length<1 || Object.keys(wire.metrics).length>64 ||
      Object.entries(wire.metrics).some(([key,value])=>!/^[A-Za-z][A-Za-z0-9_.-]{0,63}$/.test(key) ||
        !(typeof value==='boolean' || typeof value==='number' && Number.isFinite(value) ||
          typeof value==='string' && new TextEncoder().encode(value).length<=256)))
    throw new Error('OWNER_RUNPOD_RESULT_INVALID');
  const expected={run_id:runId,owner_binding_sha256:row.owner_binding_sha256,artifact_id:metric.artifact_id,
    sha256:metric.sha256,size_bytes:metric.size_bytes};
  const key=`runpod/runs/${runId}/${row.owner_binding_sha256}/${metric.artifact_id}/${metric.sha256}`;
  const chunk=await getOwnerRunpodArtifactChunk(env,{key,expected,offset:0,maxBytes:metric.size_bytes});
  if (!chunk.eof || await sha256Hex(chunk.bytes)!==metric.sha256) throw new Error('OWNER_RUNPOD_RESULT_INVALID');
  let values;try {values=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(chunk.bytes));} catch {throw new Error('OWNER_RUNPOD_RESULT_INVALID');}
  if (canonicalJson(values)!==canonicalJson(wire.metrics)) throw new Error('OWNER_RUNPOD_RESULT_INVALID');
  return {state:'completed_gpu_unverified',execution_kind:'owner_selected_python',exit_code:0,gpu_used:null,
    ...(sampled ? {worker_gpu_observation:'descendant_sm_sample'} : {}),
    ...(tensor ? {runpod_tensor_observation:{run_id:runId,plan_fingerprint:planFingerprint,
      metrics_sha256:metric.sha256,synchronized_cuda_matmuls:wire.synchronized_cuda_matmuls}} : {}),
    cleanup:'unknown',metrics:{filename:'metrics.json',size_bytes:metric.size_bytes,sha256:metric.sha256,values},
    artifacts:wire.artifacts.map(item=>({...item}))};
}

// Store the exact terminal evidence in the same D1 update as the result.
// The async status resource expires. An expired response alone proves nothing.
export function runpodTerminalBinding(owner,runId,fp,jobId,worker,terminal,resultJson) {
  return sha256Hex(JSON.stringify(['runpod-terminal-v1',owner,runId,fp,jobId,worker,terminal,resultJson]));
}

/** Persist only the verified output for the same claimed plan and receipts. */
export async function persistOwnerRunpodResult(env,context) {
  const {owner,runId,planFingerprint,job}=context;
  const before=await env.DB.prepare('SELECT p.plan_json,c.worker_fingerprint FROM training_plans p JOIN owner_runpod_execution_claims c ON c.plan_id=p.id AND c.owner_id=p.owner_id AND c.plan_fingerprint=p.fingerprint WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND c.claimed_at IS NOT NULL')
    .bind(runId,owner,planFingerprint).first();
  if (!before || typeof before.plan_json!=='string' || await sha256Hex(JSON.stringify([owner,before.plan_json]))!==planFingerprint)
    throw new Error('OWNER_RUNPOD_RESULT_INVALID');
  const result=await verifyOwnerRunpodResult(env,context);
  if (result.state!=='failed' && job.output.plan_fingerprint!==before.worker_fingerprint)
    throw new Error('OWNER_RUNPOD_RESULT_INVALID');
  const resultJson=JSON.stringify(result);
  const observation=JSON.stringify({state:'cleanup_pending',provider_terminal_state:'completed',
    observed_at:Math.floor(Date.now()/1000),runpod_terminal_binding:await runpodTerminalBinding(
      owner,runId,planFingerprint,job.id,before.worker_fingerprint,'completed',resultJson)});
  const saved=await env.DB.prepare(`UPDATE training_plans SET provider_result_json=?,provider_observation_json=?
    WHERE id=? AND owner_id=? AND fingerprint=? AND plan_json=? AND provider_result_json IS NULL AND cleanup_confirmed_at IS NULL
      AND dispatch_claimed_at IS NOT NULL AND json_valid(plan_json)
      AND json_extract(plan_json,'$.provider')='runpod_gpu'
      AND json_extract(plan_json,'$.execution_kind')='owner_selected_python'
      AND EXISTS (SELECT 1 FROM owner_runpod_execution_claims c JOIN owner_runpod_submissions s
        ON s.plan_id=c.plan_id AND s.owner_id=c.owner_id AND s.plan_fingerprint=c.plan_fingerprint
          AND s.worker_fingerprint=c.worker_fingerprint
        WHERE c.plan_id=training_plans.id AND c.owner_id=training_plans.owner_id
          AND c.plan_fingerprint=training_plans.fingerprint AND c.claimed_at IS NOT NULL
          AND s.state='accepted' AND s.provider_job_id=? AND c.worker_fingerprint=?)
      AND (SELECT COUNT(*) FROM owner_runpod_artifacts a WHERE a.plan_id=training_plans.id
        AND a.owner_id=training_plans.owner_id AND a.plan_fingerprint=training_plans.fingerprint)=?
      AND NOT EXISTS (SELECT 1 FROM json_each(?) j WHERE NOT EXISTS (
        SELECT 1 FROM owner_runpod_artifacts a WHERE a.plan_id=training_plans.id AND a.owner_id=training_plans.owner_id
          AND a.plan_fingerprint=training_plans.fingerprint AND a.state='ready'
          AND a.artifact_id=json_extract(j.value,'$.artifact_id') AND a.path=json_extract(j.value,'$.path')
          AND a.sha256=json_extract(j.value,'$.sha256') AND a.size_bytes=json_extract(j.value,'$.size_bytes')))
    RETURNING id`).bind(resultJson,observation,runId,owner,planFingerprint,before.plan_json,job.id,before.worker_fingerprint,result.artifacts.length,
      JSON.stringify(result.artifacts)).first();
  return Boolean(saved);
}

// Diagnostic only. Never promote a worker error to proof of cleanup or success.
export function runpodOutputIssue(output) {
  if (output?.state==='failed') {
    if (output.reason==='RUNPOD_GPU_IDENTITY_UNVERIFIED') return 'RUNPOD_GPU_IDENTITY_UNVERIFIED';
    if (output.reason==='OWNER_RUNPOD_EXECUTION_FAILED') return 'OWNER_RUNPOD_EXECUTION_FAILED';
    return 'RUNPOD_WORKER_FAILED';
  }
  if (output?.state==='timeout') return 'RUNPOD_WORKER_TIMEOUT';
  if (output?.state==='blocked' || output?.state==='rejected') return 'RUNPOD_WORKER_BLOCKED';
  if (output?.state==='cleanup_unknown') return 'RUNPOD_WORKER_CLEANUP_UNKNOWN';
  return 'RUNPOD_RESULT_UNVERIFIED';
}
