import {readOwnerKaggleStatus} from './owner_kaggle_receipt.js';
import {loadApprovedTrainingPlan} from './training_approved_plan.js';
import {releaseCandidate,saveKaggleComputeReceipt} from './kaggle_compute_evidence.js';

// Opt-in, with no path to the normal status progression, exports, or submission.
// Only the control worker can supply the reserved-time and private v1 evidence.
export async function reconcileKaggleCleanup(env,owner,local,delegate,isConfigured,readPlan) {
  const m=local.machine_state;
  const blocked=(reason,summary)=>({...local,status:'blocked',blocking_reason:reason,
    human_summary:summary+'実験は再送していません。',next_allowed_actions:[]});
  const unknown=()=>blocked('KAGGLE_RELEASE_UNCONFIRMED','KaggleのGPU予約の解放は未確認です。');
  if (m?.result_source!=='saved_kaggle_output' || m.state!=='completed_gpu_unverified' ||
      m.provider_terminal_state!=='complete' || m.provider_kernel_version!==1)
    return blocked('KAGGLE_RELEASE_NOT_APPLICABLE','保存済みのKaggle成功結果だけが解放照合の対象です。');
  if (m.resource_release_verified===true) return local;
  if (!isConfigured(env)) return unknown();
  try {
    const now=Math.floor(Date.now()/1000);
    const candidate=await releaseCandidate(env.DB,owner,m.run_id,m.plan_fingerprint,now);
    if (!candidate || candidate.metrics_sha256!==m.metrics?.sha256)
      return blocked('KAGGLE_CONTROL_STOP_UNCONFIRMED','停止記録と実行結果の対応を確認できません。');
    const plan=await loadApprovedTrainingPlan(env.DB,owner,m.run_id,m.plan_fingerprint);
    const value=await readOwnerKaggleStatus(env.DB,owner,m.run_id,now,receipt=>{
      if (receipt.fingerprint!==candidate.fingerprint) throw new Error('PROVIDER_BINDING_UNAVAILABLE');
      return delegate(env,owner,'training_status',{run_id:m.run_id,plan_fingerprint:m.plan_fingerprint,
        approved_plan:plan,kaggle_status_receipt:receipt,kaggle_release_check:true});
    },{release:true});
    if (value.state!=='cleanup_pending' || value.provider_state!=='complete') return unknown();
    if (value.gpu_reservation==='present')
      return blocked('KAGGLE_GPU_RESERVATION_PRESENT','アカウントにGPU予約が残っており、この実験の解放は未確認です。');
    const checked=Math.floor(Date.now()/1000);
    if (value.gpu_reservation!=='none' || checked<now || checked-now>60) return unknown();
    await saveKaggleComputeReceipt(env.DB,candidate,checked);
    const saved=await readPlan(env,owner,m.run_id,false,isConfigured);
    return saved.machine_state.resource_release_verified===true ? saved : unknown();
  } catch (error) {
    if (error?.message==='KAGGLE_KERNEL_READ_FORBIDDEN')
      return blocked(error.message,'非公開Notebookを読み取れず、解放は未確認です。');
    if (error?.message==='PROVIDER_STATUS_RATE_LIMITED')
      return blocked(error.message,'照会制限のため解放は未確認です。');
    return unknown();
  }
}
