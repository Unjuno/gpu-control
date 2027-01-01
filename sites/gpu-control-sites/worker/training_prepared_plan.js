import { sha256Hex } from './sha256.js';
import { supportsMcpTrainingSubmit } from './training_authorization.js';
import { validTrainingToolArguments } from './training_input_contract.js';
import { trainingPlanState } from './training_plan_state.js';
import { trainingControlPlaneSha } from './training_security_configuration.js';
import { planDeadlineJst } from './training_source.js';

// The caller needs both private history and live status access. No label,
// authorization, provider output or ledger credential is part of the plan.
async function pending(db,owner,id) {
  return db.prepare(`SELECT p.plan_json,p.fingerprint,p.expires_at,p.registration_id,r.repository,r.source_sha
    FROM training_plans p JOIN training_registrations r ON r.id=p.registration_id AND r.owner_id=p.owner_id
    WHERE p.owner_id=? AND p.id=? AND p.expires_at>? AND p.dispatch_claimed_at IS NULL
      AND p.cancelled_at IS NULL AND p.cancel_requested_at IS NULL AND p.dispatch_rejection IS NULL
      AND p.provider_result_json IS NULL AND p.provider_observation_json IS NULL AND p.cleanup_confirmed_at IS NULL
      AND NOT EXISTS (SELECT 1 FROM training_authorizations a WHERE a.plan_id=p.id AND a.consumed_at IS NOT NULL)`)
    .bind(owner,id,Math.floor(Date.now()/1000)).first();
}

function unavailable() {
  return {schema_version:2,status:'blocked',blocking_reason:'TRAINING_PENDING_PLAN_UNAVAILABLE',
    human_summary:'有効な未送信の計画を確認できません。新規作成や再送をせず、一覧で送信履歴と期限を確認してください。',
    machine_state:{resumed_prepared:false},next_allowed_actions:['training_list']};
}

// Recover only the original submit input. Eligibility is checked again at
// submit, which still owns all authorization, budget and one-use claims.
export async function resumePreparedPlan(env,owner,args,isConfigured) {
  if (!validTrainingToolArguments('training_status',args,env) || args.resume_prepared!==true)
    throw new Error('INVALID_ARGUMENTS');
  const id=args.run_id;
  const row=await pending(env.DB,owner,id);
  if (!row || typeof row.plan_json!=='string' || new TextEncoder().encode(row.plan_json).length>65536 ||
      !Number.isSafeInteger(row.expires_at) || await sha256Hex(JSON.stringify([owner,row.plan_json]))!==row.fingerprint)
    return unavailable();
  let plan;
  try { plan=JSON.parse(row.plan_json); } catch { return unavailable(); }
  if (!supportsMcpTrainingSubmit(plan) || plan.repository!==row.repository || plan.commit!==row.source_sha ||
      plan.registration_id!==row.registration_id || Object.hasOwn(plan,'admission_token') ||
      !['modal','runpod_gpu','kaggle','huggingface_space'].includes(plan.provider) ||
      !/^[a-f0-9]{40}$/.test(plan.control_plane_sha||'') || plan.control_plane_sha!==trainingControlPlaneSha(env) ||
      !validTrainingToolArguments('training_submit',{run_id:id,plan_fingerprint:row.fingerprint,approved_plan:plan},env))
    return unavailable();

  // The local state reader checks current admission, price, inventory and
  // budget. Do not route through live status, upload or provider execution.
  const state=await trainingPlanState(env,owner,id,false,isConfigured);
  const current=await pending(env.DB,owner,id);
  if (!current || current.fingerprint!==row.fingerprint || current.plan_json!==row.plan_json ||
      current.registration_id!==row.registration_id || current.repository!==row.repository ||
      current.source_sha!==row.source_sha || current.expires_at!==row.expires_at ||
      state.machine_state.state!=='prepared' || state.machine_state.plan_fingerprint!==row.fingerprint ||
      state.machine_state.expires_at!==row.expires_at || row.expires_at<=Math.floor(Date.now()/1000)) return unavailable();
  const m={...state.machine_state,provider:plan.provider,submitted:false,...planDeadlineJst(row.expires_at)};
  if (state.status!=='ok' || state.blocking_reason || !state.next_allowed_actions.includes('training_submit'))
    return {...state,status:'blocked',blocking_reason:state.blocking_reason||'TRAINING_PENDING_PLAN_UNAVAILABLE',
      next_allowed_actions:state.next_allowed_actions.filter(action=>action!=='training_submit'),
      machine_state:{...m,resumed_prepared:false}};
  return {...state,approved_plan:plan,
    machine_state:{...m,resumed_prepared:true,...(plan.provider==='runpod_gpu'?{exact_paid_plan_approval_required:true}:{})},
    human_summary:'保存済みの未送信計画を取得しました。期限は変わりません。'+
      (plan.provider==='runpod_gpu' ? (m.billing_notice||'')+'この有料計画の個別承認が必要です。' :
        '実行指示がある場合だけ、元の計画のまま送信してください。')};
}
