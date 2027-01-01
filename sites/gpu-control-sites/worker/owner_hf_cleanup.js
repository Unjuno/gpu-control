import { loadOwnerHfExecutionContext } from './owner_hf_execution_context.js';

// A Space signs only a resource-release observation. The private adapter
// forwards it only after staging cleanup. Neither model results nor an MCP
// caller may assert release. Bind to the persisted report and one-use claim.
export async function confirmHfCleanup(env, owner, run, fingerprint, proof, now) {
  if (typeof proof !== 'string' || !/^[a-f0-9]{64}$/.test(proof) ||
      env.OWNER_HF_RESULT_READ_ENABLED !== 'true' || !Number.isSafeInteger(now)) return false;
  try {
    const ctx=await loadOwnerHfExecutionContext(env.DB,owner,run,fingerprint);
    const revision=ctx.approved_plan.expected_space_revision;
    const row=await env.DB.prepare(`SELECT provider_result_json FROM training_plans
      WHERE owner_id=? AND id=? AND fingerprint=?`).bind(owner,run,fingerprint).first();
    if (typeof row?.provider_result_json!=='string' || row.provider_result_json.length>65536) return false;
    const result=JSON.parse(row.provider_result_json);
    const o=result?.hf_tensor_observation;
    if (result?.state!=='completed_gpu_unverified' || result.gpu_used!==null || !o ||
        o.run_id!==run || o.plan_fingerprint!==fingerprint || o.space_revision!==revision ||
        !/^[a-f0-9]{40}$/.test(revision) || !/^[a-f0-9]{64}$/.test(result.report_sha256) ||
        o.report_sha256!==result.report_sha256 || !Number.isSafeInteger(o.commands) || o.commands>2048 ||
        !Number.isSafeInteger(o.synchronized_cuda_matmuls) || o.synchronized_cuda_matmuls<1 ||
        o.synchronized_cuda_matmuls>=o.commands) return false;
    const message=['gpu-control/hf-released/v1',owner,run,fingerprint,revision,result.report_sha256,
      o.commands,o.synchronized_cuda_matmuls].join('\n');
    const bytes=Uint8Array.from(atob(env.OWNER_HF_CLAIM_KEY_B64),c=>c.charCodeAt(0));
    if (bytes.length!==32) return false;
    const key=await crypto.subtle.importKey('raw',bytes,{name:'HMAC',hash:'SHA-256'},false,['verify']);
    bytes.fill(0);
    const mac=Uint8Array.from(proof.match(/../g),h=>parseInt(h,16));
    if (!await crypto.subtle.verify('HMAC',key,mac,new TextEncoder().encode(message))) return false;
    const updated=await env.DB.prepare(`UPDATE training_plans SET cleanup_confirmed_at=COALESCE(cleanup_confirmed_at,?)
      WHERE owner_id=? AND id=? AND fingerprint=? AND plan_json=? AND provider_result_json=?
        AND dispatch_claimed_at IS NOT NULL AND dispatch_rejection IS NULL
        AND EXISTS(SELECT 1 FROM owner_hf_execution_claims c
          JOIN training_authorizations a ON a.owner_id=c.owner_id AND a.plan_id=c.plan_id AND a.fingerprint=c.fingerprint
          WHERE c.owner_id=training_plans.owner_id AND c.plan_id=training_plans.id AND c.fingerprint=training_plans.fingerprint
            AND a.consumed_at=training_plans.dispatch_claimed_at AND a.authorized_by=c.owner_id
            AND c.space_revision=? AND c.claimed_at BETWEEN a.consumed_at AND ?)`)
      .bind(now,owner,run,fingerprint,ctx.saved_plan_json,row.provider_result_json,revision,now).run();
    return (updated?.meta?.changes ?? updated?.changes ?? 0)===1;
  } catch { return false; }
}

export function hfObservationSummary(state) {
  const n=state.hf_tensor_observation?.synchronized_cuda_matmuls;
  if (!Number.isSafeInteger(n) || n<1) return 'GPU使用と資源解放は未確認です。';
  return `評価用プロセスがCUDA行列積を${n}回同期しました。モデル全体のGPU使用は未確認です。`+
    (state.cleanup_state==='confirmed'?'ZeroGPUの解放と一時ファイルの削除を確認しました。':'資源解放は未確認です。');
}

// A targeted recovery request must never advance another provider or send
// work to a generic route. Default status reads of saved results stay local.
export async function reconcileHfCleanup(env,owner,local,delegate,isConfigured,readPlan) {
  const m=local.machine_state;
  const blocked={...local,status:'blocked',blocking_reason:'HF_RELEASE_UNCONFIRMED',
    next_allowed_actions:[],human_summary:'ZeroGPUの解放を照合できません。実験は再送していません。'};
  if (m?.state!=='completed_gpu_unverified'||!m.hf_tensor_observation) return blocked;
  if (m.cleanup_state==='confirmed') return local;
  if (env.OWNER_HF_RESULT_READ_ENABLED!=='true'||!isConfigured(env)) return blocked;
  try {
    const {owner:boundOwner,...bound}=await loadOwnerHfExecutionContext(env.DB,owner,m.run_id,m.plan_fingerprint);
    const receipt=await delegate(env,boundOwner,'training_status',{...bound,owner_hf_result_request:{}});
    if (!await confirmHfCleanup(env,owner,m.run_id,m.plan_fingerprint,receipt?.release_proof,
          Math.floor(Date.now()/1000))) return blocked;
    const saved=await readPlan(env,owner,m.run_id,false,isConfigured);
    return {...saved,human_summary:hfObservationSummary(saved.machine_state)};
  } catch { return blocked; }
}
