import {pendingKaggleSend} from './kaggle_isolation.js';
import {senderDiagnostic} from './owner_provider_claims.js';

// Only project stored facts. A stopped sender is not evidence of Kaggle
// accepting, rejecting, finishing or releasing a GPU. Do not use this view
// to modify the execution claim, reservation, authorization or cleanup.
async function recordedTransfer(env,owner,runId) {
  try {
    const row=await env.DB.prepare(`SELECT
        CASE WHEN d.state='completed' AND d.provider_version=1 AND
          d.dataset_id=k.dataset_id AND k.dataset_version=1 THEN 1 END AS dataset_version,
        CASE WHEN ds.stopped_at BETWEEN p.dispatch_claimed_at AND ks.stopped_at
          AND ks.stopped_at<=? AND ds.sandbox_id IS NOT NULL AND ks.sandbox_id IS NOT NULL
          AND ds.sandbox_id<>ks.sandbox_id AND ds.not_created_at IS NULL AND ks.not_created_at IS NULL
          THEN 1 END AS stopped,ks.sender_stage,ks.sender_http_status AS http_status
      FROM training_plans p
      JOIN owner_provider_operation_claims k
        ON (k.plan_id,k.owner_id,k.fingerprint)=(p.id,p.owner_id,p.fingerprint)
      JOIN owner_provider_operation_claims d
        ON (d.plan_id,d.owner_id,d.fingerprint)=(p.id,p.owner_id,p.fingerprint)
      JOIN owner_kaggle_sandboxes ds ON (ds.plan_id,ds.owner_id,ds.fingerprint,ds.operation,ds.binding_sha256)
        =(d.plan_id,d.owner_id,d.fingerprint,d.operation,d.binding_sha256)
      JOIN owner_kaggle_sandboxes ks ON (ks.plan_id,ks.owner_id,ks.fingerprint,ks.operation,ks.binding_sha256)
        =(k.plan_id,k.owner_id,k.fingerprint,k.operation,k.binding_sha256)
      WHERE p.owner_id=? AND p.id=? AND p.fingerprint=?
        AND d.operation='kaggle_dataset_create' AND k.operation='kaggle_kernel_push'
        AND k.state='sending' AND k.provider_version IS NULL`)
      .bind(Math.floor(Date.now()/1000),owner,runId,env.OWNER_ISOLATED_KAGGLE_FINGERPRINT).first();
    if (row?.dataset_version===1 && row.stopped===1)
      return {dataset_receipt_version:1,control_senders:'stopped',sender_diagnostic:senderDiagnostic(row)};
  } catch { /* Missing legacy diagnostics do not grant another send. */ }
  return {dataset_receipt_version:null,control_senders:'unknown',sender_diagnostic:null};
}

// The isolated run can fall outside the 50-row history page. The owner must
// still see the unresolved boundary without a remote probe or any new plan.
export async function pendingKaggleHistory(env,owner,onlyRunId=null) {
  const pending=await pendingKaggleSend(env,owner);
  if (!pending) return null;
  const runId=pending.details.possible_previous_run_id;
  if (onlyRunId && runId && runId!==onlyRunId) return null;
  const evidence=runId ? await recordedTransfer(env,owner,runId) : {};
  const action='Notebookの受付、GPU実行と解放は未確認です。この記録だけでは認証エラーとは判断できません。再送や自動照会はせず、同じNotebookの受付記録が必要です。';
  return {reason:pending.reason,...(runId ? {run_id:runId,...evidence,kernel_receipt_version:null} : {}),
    provider:'kaggle',saved_evidence_only:true,automatic_retry_allowed:false,
    resubmit_allowed:false,cleanup_state:'unknown',next_allowed_actions:[],
    owner_action:!runId ? pending.summary : (evidence.control_senders==='stopped'
      ? '入力Datasetはバージョン1を記録し、送信処理2件は停止済みです。' : '')+action};
}

export function unresolvedKaggleFields(reason) {
  return {state:'uncertain',result_available:false,cleanup_state:'unknown',
    resubmit_allowed:false,automatic_retry_allowed:false,blocking_reason:reason,next_allowed_actions:[]};
}

export async function isolatedKaggleReply(env,owner,local) {
  const state=local?.machine_state;
  if (!state || state.cleanup_state!=='unknown' || state.execution_kind!=='owner_selected_python' ||
      typeof state.plan_fingerprint!=='string'||state.plan_fingerprint!==env.OWNER_ISOLATED_KAGGLE_FINGERPRINT)
    return null;
  const history=await pendingKaggleHistory(env,owner,state.run_id);
  if (!history) return null;
  return {schema_version:2,status:'blocked',blocking_reason:history.reason,
    human_summary:history.owner_action,
    machine_state:{run_id:state.run_id,state:'uncertain',provider:'kaggle',execution_kind:'owner_selected_python',
      cleanup_state:'unknown',result_available:false,resubmit_allowed:false,automatic_retry_allowed:false,
      kaggle_recovery:history},next_allowed_actions:['training_list']};
}
