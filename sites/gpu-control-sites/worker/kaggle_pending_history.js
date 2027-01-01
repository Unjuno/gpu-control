import {reviewedMountStop} from './kaggle_mount_stop.js';
import {senderDiagnostic} from './owner_provider_claims.js';

// This projection may suppress a poll. It must never be used to grant a
// dispatch, isolate a lease, release money or infer provider cleanup.
function history(row) {
  const recorded=row?.dataset_version===1 && row.stopped===1;
  const evidence={dataset_receipt_version:recorded?1:null,control_senders:recorded?'stopped':'unknown',
    sender_diagnostic:recorded?senderDiagnostic(row):null,kernel_receipt_version:null};
  const action='Notebookの受付、GPU実行と解放は未確認です。この記録だけでは認証エラーとは判断できません。再送や自動照会はせず、同じNotebookの受付記録が必要です。';
  return {reason:row?'KAGGLE_PREVIOUS_SEND_UNCONFIRMED':'KAGGLE_PREVIOUS_SEND_LOOKUP_UNAVAILABLE',
    ...(row?{run_id:row.id,...evidence}:{}),provider:'kaggle',saved_evidence_only:true,automatic_retry_allowed:false,
    resubmit_allowed:false,cleanup_state:'unknown',next_allowed_actions:[],
    owner_action:!row ? '以前のKaggle送信記録を照合できません。再送や自動照会はしません。' :
      (recorded?'入力Datasetはバージョン1を記録し、送信処理2件は停止済みです。':'')+action};
}

// Keep the original hold first for clients using singular kaggle_recovery.
// A stopped validation or rejected sender remains protected after rotation of
// the operator selections. A live sender or a reported version can still be
// reconciled normally. Both history views use this same owner-bound snapshot.
export async function pendingKaggleRecords(env,owner,onlyRunId=null) {
  const now=Math.floor(Date.now()/1000);
  const configured=env.OWNER_ISOLATED_KAGGLE_FINGERPRINT;
  const fp=typeof configured==='string' && /^[a-f0-9]{64}$/.test(configured)?configured:null;
  const [run=null,stopFp=null]=reviewedMountStop(env.OWNER_KAGGLE_VALIDATION_STOP,now).params;
  const validId=row=>typeof row?.id==='string' && /^[a-f0-9]{32}$/.test(row.id);
  // Apply the display limit after resolving the page. The holds and the
  // paginated history are independently ordered.
  const read=(diagnostics,unavailable=false)=>env.DB.prepare(`SELECT p.id${diagnostics?`,
        CASE WHEN d.state='completed' AND d.provider_version=1 AND
          d.dataset_id=k.dataset_id AND k.dataset_version=1 THEN 1 END AS dataset_version,
        CASE WHEN ds.stopped_at BETWEEN p.dispatch_claimed_at AND ks.stopped_at
          AND ks.stopped_at<=? AND ds.sandbox_id IS NOT NULL AND ks.sandbox_id IS NOT NULL
          AND ds.sandbox_id<>ks.sandbox_id AND ds.not_created_at IS NULL AND ks.not_created_at IS NULL
          THEN 1 END AS stopped,ks.sender_stage,ks.sender_http_status AS http_status`:''}
      FROM training_plans p
      JOIN owner_provider_operation_claims k
        ON (k.plan_id,k.owner_id,k.fingerprint)=(p.id,p.owner_id,p.fingerprint)
      ${diagnostics?`LEFT JOIN owner_provider_operation_claims d
        ON (d.plan_id,d.owner_id,d.fingerprint)=(p.id,p.owner_id,p.fingerprint) AND d.operation='kaggle_dataset_create'
      LEFT JOIN owner_kaggle_sandboxes ds ON (ds.plan_id,ds.owner_id,ds.fingerprint,ds.operation,ds.binding_sha256)
        =(d.plan_id,d.owner_id,d.fingerprint,d.operation,d.binding_sha256)
      LEFT JOIN owner_kaggle_sandboxes ks ON (ks.plan_id,ks.owner_id,ks.fingerprint,ks.operation,ks.binding_sha256)
        =(k.plan_id,k.owner_id,k.fingerprint,k.operation,k.binding_sha256)`:''}
      WHERE p.owner_id=? AND p.dispatch_claimed_at IS NOT NULL AND p.dispatch_rejection IS NULL
        AND p.cleanup_confirmed_at IS NULL AND p.provider_result_json IS NULL
        AND json_extract(p.plan_json,'$.provider')='kaggle'
        AND k.operation='kaggle_kernel_push' AND k.state='sending' AND k.provider_version IS NULL
        ${unavailable?'':`AND NOT EXISTS(SELECT 1 FROM owner_kaggle_kernel_observations o WHERE o.plan_id=p.id)
        AND (p.fingerprint=? OR (p.id=? AND p.fingerprint=?)
          ${diagnostics?`OR (ks.stopped_at IS NOT NULL AND ks.not_created_at IS NULL
            AND (ks.sender_stage='validate' OR ks.sender_http_status=403))`:''})`}
        ${onlyRunId?'AND p.id=?':''}
      ORDER BY CASE WHEN p.fingerprint=? THEN 0 WHEN p.id=? THEN 1 ELSE 2 END,p.dispatch_claimed_at,p.id`)
    .bind(...(diagnostics?[now]:[]),owner,...(unavailable?[]:[fp,run,stopFp]),...(onlyRunId?[onlyRunId]:[]),fp,run).all();
  try {
    let rows;
    try { rows=await read(true); }
    catch(error) {
      if (!/no such (table|column)/i.test(error?.message||'')) throw error;
      // Older schemas still have the configured holds but no sender detail.
      rows=await read(false);
    }
    return rows.results.map(row=>history(validId(row)?row:null));
  } catch {
    // The diagnostic or observation table may be offline. A smaller claim
    // read still identifies exactly which sends lack a kernel version.
    try {
      const {results}=await read(false,true);
      return results.map(row=>validId(row)?{...history(null),run_id:row.id}:history(null));
    } catch { return [history(null)]; }
  }
}

// If the entire claim ledger is unavailable, suppress a refresh only for
// unresolved runs. Keep saved output and validated notebook phases readable.
export function kaggleRecoveryFor(records,run) {
  if (run.provider!=='kaggle' || run.cleanup_state!=='unknown' || run.result_available) return null;
  const exact=records.find(item=>item.run_id===run.run_id);
  if (exact) return exact;
  const unavailable=records.find(item=>!item.run_id);
  if (!unavailable || run.provider_kernel_version===1 ||
      ['succeeded','completed_gpu_unverified','failed','cancelled','blocked'].includes(run.state)) return null;
  return {...unavailable,run_id:run.run_id};
}

export function unresolvedKaggleFields(reason) {
  return {state:'uncertain',result_available:false,cleanup_state:'unknown',
    resubmit_allowed:false,automatic_retry_allowed:false,blocking_reason:reason,next_allowed_actions:[]};
}

export async function isolatedKaggleReply(env,owner,local) {
  const state=local?.machine_state;
  if (!state || state.cleanup_state!=='unknown' || state.execution_kind!=='owner_selected_python' ||
      state.provider!=='kaggle') return null;
  const recovery=kaggleRecoveryFor(await pendingKaggleRecords(env,owner,state.run_id),state);
  if (!recovery) return null;
  return {schema_version:2,status:'blocked',blocking_reason:recovery.reason,
    human_summary:recovery.owner_action,
    machine_state:{run_id:state.run_id,state:'uncertain',provider:'kaggle',execution_kind:'owner_selected_python',
      cleanup_state:'unknown',result_available:false,resubmit_allowed:false,automatic_retry_allowed:false,
      kaggle_recovery:recovery},next_allowed_actions:['training_list']};
}
