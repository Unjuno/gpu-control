import {reviewedMountStop} from './kaggle_mount_stop.js';
import {evaluationWindow,evaluationEvidence} from './kaggle_evaluation_window.js';
import {NO_WHEELS,standaloneCudaManifest} from './standalone_evaluation.js';
import {sha256Hex} from './sha256.js';

// Stored evidence for the protected run. Independent admission is separate. This read
// never polls Kaggle and never releases or weakens the atomic dispatch gate.
export async function pendingKaggleSend(env, owner) {
  const fp=env.OWNER_ISOLATED_KAGGLE_FINGERPRINT;
  if (typeof fp!=='string' || !/^[a-f0-9]{64}$/.test(fp)) return null;
  try {
    const row=await env.DB.prepare(`SELECT p.id FROM training_plans p
      JOIN owner_provider_operation_claims k
        ON (k.plan_id,k.owner_id,k.fingerprint)=(p.id,p.owner_id,p.fingerprint)
      WHERE p.owner_id=? AND p.fingerprint=? AND p.dispatch_claimed_at IS NOT NULL
        AND p.dispatch_rejection IS NULL AND p.cleanup_confirmed_at IS NULL
        AND p.provider_result_json IS NULL AND json_extract(p.plan_json,'$.provider')='kaggle'
        AND k.operation='kaggle_kernel_push' AND k.state='sending' AND k.provider_version IS NULL
        AND NOT EXISTS(SELECT 1 FROM owner_kaggle_kernel_observations o WHERE o.plan_id=p.id)
      LIMIT 1`).bind(owner,fp).first();
    if (row===null) return null;
    if (typeof row?.id==='string' && /^[a-f0-9]{32}$/.test(row.id)) return {
      reason:'KAGGLE_PREVIOUS_SEND_UNCONFIRMED',
      summary:'以前のKaggle送信が未確定です。新規実行・再送はせず、既存の履歴を確認してください。この記録だけでは認証エラーとは判断できません。',
      details:{possible_previous_run_id:row.id,resubmit_allowed:false},
    };
  } catch { /* Missing state cannot authorize a provider request. */ }
  return {reason:'KAGGLE_PREVIOUS_SEND_LOOKUP_UNAVAILABLE',
    summary:'以前のKaggle送信記録を照合できません。新規実行・再送はせず、保存済みの履歴を確認してください。',
    details:{resubmit_allowed:false}};
}

// An owner-reviewed fingerprint narrows an unresolved lease, never releases it.
// Both dispatch and blocker lookup bind the prospective plan ID in D1.
export function isolatedKaggleLease(reservation, runId, now) {
  const match=isolationMatch(reservation,runId,now);
  const stop=match.stop;
  const continuation=reservation?.kind==='owner_kaggle_stage' && reservation.independentEvaluation?.window;
  if (continuation && (!match.sql || !stop?.anchor || reservation.kaggleStoppedFenceReady!==true))
    return {cte:'',params:[],sql:'',args:[],require:'AND 0'};
  if (!match.sql || !stop.cte) return {sql:match.sql ? `AND NOT ${match.sql}` : '',args:match.args,cte:'',params:[]};
  const kaggle=reservation.kind==='owner_kaggle_stage';
  const target=kaggle ? `json_extract(q.plan_json,'$.provider')='kaggle'
      AND q.fingerprint=? AND q.plan_json=? ${stop.independent}` :
    `json_extract(q.plan_json,'$.provider') IN ('modal','runpod_gpu','huggingface_space')`;
  const guard=`AND NOT EXISTS (SELECT 1 FROM mount_stop m JOIN training_plans q ON q.owner_id=m.owner_id
    WHERE (p.id,p.owner_id,p.fingerprint)=(m.id,m.owner_id,m.fingerprint)
      AND q.id=? AND q.id<>p.id AND q.dispatch_claimed_at IS NULL AND q.cancelled_at IS NULL
      AND q.cancel_requested_at IS NULL AND json_extract(q.plan_json,'$.execution_kind')='owner_selected_python'
      AND json_type(q.plan_json,'$.checkpoint_source') IS NULL
      AND json_extract(q.plan_json,'$.manifest.task') IN ('train','evaluate')
      AND (json_extract(q.plan_json,'$.commit')<>m.source_sha OR json_extract(q.plan_json,'$.manifest.entrypoint')<>m.file)
      AND (${target}))`;
  if (continuation) {
    // Positive proof is required even if a protected row were to disappear
    // between preflight and the claim. Never rely solely on an absent blocker.
    return {cte:stop.cte+`, permitted AS MATERIALIZED (
        SELECT p.id,p.owner_id,m.id AS stopped_id FROM training_plans p
        JOIN mount_stop m ON m.owner_id=p.owner_id WHERE ${match.sql})`,
      params:[...stop.params,...match.args],
      join:'LEFT JOIN permitted v ON v.owner_id=p.owner_id AND p.id IN (v.id,v.stopped_id)',
      sql:'AND v.id IS NULL',args:[],
      require:'AND EXISTS (SELECT 1 FROM permitted v WHERE v.owner_id=training_plans.owner_id)'};
  }
  return {cte:stop.cte,params:stop.params,sql:`AND NOT ${match.sql} ${guard}`,
    args:[...match.args,runId,...(kaggle?[reservation.independentEvaluation.fingerprint,reservation.independentEvaluation.json]:[])]};
}

// Show an option only when the same protected send and all three stopped
// resources can be identified. The dispatch claim repeats this in D1.
const heldSendJoins=`
    JOIN owner_kaggle_stage_stops s ON s.plan_id=p.id AND s.owner_id=p.owner_id AND s.fingerprint=p.fingerprint
    JOIN owner_provider_operation_claims d ON d.plan_id=p.id AND d.owner_id=p.owner_id AND d.fingerprint=p.fingerprint
      AND d.operation='kaggle_dataset_create' AND d.state='completed' AND d.provider_version=1
    JOIN owner_provider_operation_claims k ON k.plan_id=p.id AND k.owner_id=p.owner_id AND k.fingerprint=p.fingerprint
      AND k.operation='kaggle_kernel_push' AND k.state='sending' AND k.provider_version IS NULL
      AND k.dataset_id=d.dataset_id AND k.dataset_version=d.provider_version
    JOIN owner_kaggle_sandboxes ds ON ds.plan_id=p.id AND ds.owner_id=p.owner_id AND ds.fingerprint=p.fingerprint
      AND ds.operation=d.operation AND ds.binding_sha256=d.binding_sha256
    JOIN owner_kaggle_sandboxes ks ON ks.plan_id=p.id AND ks.owner_id=p.owner_id AND ks.fingerprint=p.fingerprint
      AND ks.operation=k.operation AND ks.binding_sha256=k.binding_sha256`;
const heldSendEvidence=`
    AND (s.observed_at BETWEEN p.dispatch_claimed_at AND ?
      AND ds.stopped_at BETWEEN s.observed_at AND ?
      AND ks.stopped_at BETWEEN ds.stopped_at AND ?)
      AND (ds.sandbox_id IS NOT NULL AND ks.sandbox_id IS NOT NULL AND ds.sandbox_id<>ks.sandbox_id
      AND ds.not_created_at IS NULL AND ks.not_created_at IS NULL
      AND p.provider_result_json IS NULL)
      AND (json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
      AND json_extract(p.plan_json,'$.provider')='kaggle'
      AND json_type(p.plan_json,'$.dataset_verification_runtime_seconds') IS NULL
      AND json_extract(p.plan_json,'$.commit')=s.source_commit)`;

function isolationMatch(reservation, runId, now) {
  const fp=reservation?.isolatedKaggleFingerprint;
  const kaggle=reservation?.kind==='owner_kaggle_stage';
  const grant=reservation?.independentEvaluation;
  if (typeof fp!=='string'||!/^[a-f0-9]{64}$/.test(fp)||
      reservation.source!=='owner_selected_training'||(kaggle && (!grant || grant.until<=now)))
    return {sql:'',args:[]};
  const stop=evaluationEvidence(reviewedMountStop(reservation.kaggleMountStop,now),kaggle && grant?.window,now);
  if (!stop) return {sql:'',args:[]};
  // Re-evaluate against the same DB snapshot as the atomic dispatch claim.
  // A second request cannot follow a lost response, even after cleanup.
  // Keep conjunctions balanced. D1 also counts the outer lease and UPDATE
  // predicates against the expression depth limit. All tests stay atomic.
  const target=kaggle ? `(p.id=? AND q.fingerprint=? AND q.plan_json=?
      AND p.dispatch_claimed_at IS NOT NULL AND p.dispatch_rejection IS NULL
      AND p.cleanup_confirmed_at IS NULL AND p.cancel_requested_at IS NULL
      AND q.dispatch_claimed_at IS NULL AND q.cancelled_at IS NULL AND q.cancel_requested_at IS NULL)
      AND (json_extract(q.plan_json,'$.provider')='kaggle'
      AND json_extract(q.plan_json,'$.repository')<>json_extract(p.plan_json,'$.repository') COLLATE NOCASE
      AND json_extract(q.plan_json,'$.commit')<>s.source_commit
      AND json_extract(p.plan_json,'$.manifest.task')='train'
      AND json_extract(q.plan_json,'$.manifest.task')='evaluate'
      AND json_extract(q.plan_json,'$.manifest.entrypoint')<>json_extract(p.plan_json,'$.manifest.entrypoint'))
      AND NOT EXISTS (SELECT 1 FROM training_plans prior WHERE prior.owner_id=p.owner_id
        AND prior.id<>p.id AND prior.dispatch_claimed_at>=p.dispatch_claimed_at
        AND json_extract(prior.plan_json,'$.provider')='kaggle'${stop.exclude})${stop.anchor||''}${stop.independent}` :
    `json_extract(q.plan_json,'$.provider') IN ('modal','runpod_gpu','huggingface_space')`;
  return {stop,args:[fp,runId,now,now,now,...(kaggle?[grant.previous,grant.fingerprint,grant.json]:[])],sql:`EXISTS (
    SELECT 1 FROM training_plans q
    ${heldSendJoins}
    WHERE (p.fingerprint=? AND q.id=? AND q.owner_id=p.owner_id AND q.id<>p.id)
      ${heldSendEvidence}
      AND json_extract(q.plan_json,'$.execution_kind')='owner_selected_python'
      AND (json_type(q.plan_json,'$.checkpoint_source') IS NULL
      AND length(json_extract(q.plan_json,'$.commit'))=40
      AND json_extract(q.plan_json,'$.manifest.task') IN ('train','evaluate'))
      AND (json_extract(q.plan_json,'$.commit')<>s.source_commit
        OR json_extract(q.plan_json,'$.manifest.task')<>json_extract(p.plan_json,'$.manifest.task')
        OR json_extract(q.plan_json,'$.manifest.entrypoint')<>json_extract(p.plan_json,'$.manifest.entrypoint'))
      AND NOT EXISTS (SELECT 1 FROM owner_kaggle_kernel_observations h WHERE h.plan_id=p.id)
      AND (${target})
  )`};
}

// The operator selects one independent file, never supplies a command or a
// replacement for the old job. The normal source, budget and authorization
// gates still apply. No field submitted to MCP can install this decision.
function selectedEvaluation(env, previous, now) {
  const raw=env.OWNER_KAGGLE_INDEPENDENT_EVALUATION;
  if (typeof raw!=='string' || raw.length>1024 || !previous) return null;
  let v;
  try {v=JSON.parse(raw);} catch {return null;}
  if (!v || Object.keys(v).sort().join(',')!=='commit,entrypoint,previous,repository,runtime_seconds,until' ||
      v.previous!==previous || !Number.isSafeInteger(v.until) || v.until<=now || v.until>now+86400 ||
      v.runtime_seconds!==120 ||
      typeof v.repository!=='string'||!/^[a-z0-9][a-z0-9-]{0,38}\/[a-z0-9_.-]{1,100}$/.test(v.repository)||
      typeof v.commit!=='string'||!/^[a-f0-9]{40}$/.test(v.commit)||
      typeof v.entrypoint!=='string'||v.entrypoint.length>240||!/^(?:[a-zA-Z0-9_-]+\/)*[a-zA-Z0-9_-]+\.py$/.test(v.entrypoint))
    return null;
  return v;
}

export async function independentKaggleHint(env,owner,pending,now=Math.floor(Date.now()/1000)) {
  const previous=pending?.details?.possible_previous_run_id;
  const v=selectedEvaluation(env,previous,now);
  const window=evaluationWindow(env,previous,now);
  if (window) {
    if (v) return null;
    const stop=evaluationEvidence(reviewedMountStop(env.OWNER_KAGGLE_VALIDATION_STOP,now),window,now);
    if (!stop) return null;
    try {
      const row=await env.DB.prepare(`WITH ${stop.cte} SELECT p.id FROM training_plans p
        ${heldSendJoins}
        WHERE p.id=? AND p.owner_id=? AND p.fingerprint=? AND p.cancel_requested_at IS NULL
          ${heldSendEvidence}
          AND p.cleanup_confirmed_at IS NULL AND p.dispatch_rejection IS NULL
          AND NOT EXISTS (SELECT 1 FROM owner_kaggle_kernel_observations h WHERE h.plan_id=p.id)
          AND p.cancelled_at IS NULL AND json_extract(p.plan_json,'$.manifest.task')='train'
          AND NOT EXISTS (SELECT 1 FROM training_plans prior WHERE prior.owner_id=p.owner_id AND prior.id<>p.id
            AND prior.dispatch_claimed_at>=p.dispatch_claimed_at AND json_extract(prior.plan_json,'$.provider')='kaggle'${stop.exclude})
          ${stop.anchor}`).bind(...stop.params,previous,owner,env.OWNER_ISOLATED_KAGGLE_FINGERPRINT,now,now,now).first();
      if (row?.id!==previous) return null;
    } catch {return null;}
    return {mode:'verified_continuation',until:window.until,task:'evaluate',runtime_seconds:120,
      additional_packages:false,output:'metrics.json',max_cost_microusd:0,
      preflight_required:true,can_resubmit_previous:false};
  }
  if (!v) return null;
  const stop=reviewedMountStop(env.OWNER_KAGGLE_VALIDATION_STOP,now);
  try {
    const first=await env.DB.prepare(`${stop.cte?'WITH '+stop.cte+' ':''}SELECT p.id FROM training_plans p WHERE p.id=? AND p.owner_id=?
      AND p.fingerprint=? AND p.cancel_requested_at IS NULL
      AND json_extract(p.plan_json,'$.repository')<>? COLLATE NOCASE
      AND json_extract(p.plan_json,'$.commit')<>? AND json_extract(p.plan_json,'$.manifest.task')='train'
      AND json_extract(p.plan_json,'$.manifest.entrypoint')<>?
      AND NOT EXISTS (SELECT 1 FROM training_plans prior WHERE prior.owner_id=p.owner_id AND prior.id<>p.id
        AND prior.dispatch_claimed_at>=p.dispatch_claimed_at AND json_extract(prior.plan_json,'$.provider')='kaggle'${stop.exclude})${stop.hint}`)
      .bind(...stop.params,v.previous,owner,env.OWNER_ISOLATED_KAGGLE_FINGERPRINT,v.repository,v.commit,v.entrypoint,
        ...(stop.cte?[v.commit,v.entrypoint,env.OWNER_KAGGLE_STAGE_IMAGE_ID]:[])).first();
    if (first?.id!==v.previous) return null;
  } catch {return null;}
  const {previous:ignoredPrevious,...hint}=v;
  return {...hint,task:'evaluate',additional_packages:false,output:'metrics.json',max_cost_microusd:0,
    preflight_required:true,can_resubmit_previous:false};
}

export async function kagglePlanGate(env,owner,runId,fingerprint,plan,now) {
  const blocker=await pendingKaggleSend(env,owner);
  if (!blocker) return {blocker:null};
  const previous=blocker.details.possible_previous_run_id;
  const selection=selectedEvaluation(env,previous,now);
  const window=evaluationWindow(env,previous,now);
  if (selection && window) return {blocker};
  const scope=window?{...window,runtime_seconds:120,repository:plan.repository,commit:plan.commit,
    entrypoint:plan.manifest?.entrypoint}:selection;
  if (!scope || !Number.isSafeInteger(now) || plan.provider!=='kaggle' ||
      plan.execution_kind!=='owner_selected_python' || plan.repository!==scope.repository ||
      plan.commit!==scope.commit || plan.manifest?.entrypoint!==scope.entrypoint ||
      plan.runtime_seconds!==scope.runtime_seconds || plan.provider_max_cost_microusd!==0 ||
      plan.paid_fallback_allowed!==false || plan.gpu_count!==1 || plan.accelerator!=='NvidiaTeslaT4' ||
      !standaloneCudaManifest('kaggle',plan.manifest) || plan.experiment_overlay?.lock_text!==NO_WHEELS ||
      plan.lock_sha256!==await sha256Hex(NO_WHEELS) || 'checkpoint_source' in plan ||
      'dataset_verification_runtime_seconds' in plan || 'kaggle_runtime_package_names' in plan ||
      'kaggle_runtime_packages' in plan) return {blocker};
  const json=JSON.stringify(plan);
  if (fingerprint!==await sha256Hex(JSON.stringify([owner,json]))) return {blocker};
  const isolation={isolatedKaggleFingerprint:env.OWNER_ISOLATED_KAGGLE_FINGERPRINT,kaggleMountStop:env.OWNER_KAGGLE_VALIDATION_STOP,
    independentEvaluation:{previous:scope.previous,until:scope.until,json,fingerprint,...(window?{window}:{})}};
  const match=isolationMatch({...isolation,kind:'owner_kaggle_stage',source:'owner_selected_training'},runId,now);
  if (match.sql) try {
    const ok=await env.DB.prepare(`${match.stop.cte?'WITH '+match.stop.cte+' ':''}SELECT p.id
      FROM training_plans p WHERE p.owner_id=? AND p.id=? AND ${match.sql}`)
      .bind(...match.stop.params,owner,scope.previous,...match.args).first();
    if (ok?.id===scope.previous) return {blocker:null,isolation};
  } catch { /* An incomplete receipt or unavailable database is never a grant. */ }
  return {blocker};
}

// This fragment is evaluated only inside the exact stage + two stopped
// sender + versioned private observation joins in holdsTrainingLease.
// The operator identifies a waiting notebook, never a new authorization.
// The next plan is still subject to normal one-shot admission and budgets.
export function queuedEvaluationScope(reservation,runId,now) {
  const closed={sql:'',args:[]};
  const provider=reservation?.kind==='owner_runpod_stage'?'runpod_gpu':
    reservation?.kind==='owner_hf_evaluation'?'huggingface_space':null;
  const raw=reservation?.kaggleWaitingEvaluation;
  if (!provider || reservation.source!=='owner_selected_training' || reservation.kaggleStoppedFenceReady!==true ||
      typeof raw!=='string' || raw.length>1024 || !Number.isSafeInteger(now)) return closed;
  let v;
  try {v=JSON.parse(raw);} catch {return closed;}
  if (!v || Object.keys(v).sort().join(',')!=='fingerprint,huggingface_space,run,runpod_gpu,until' ||
      typeof v.run!=='string' || !/^[a-f0-9]{32}$/.test(v.run) ||
      typeof v.fingerprint!=='string' || !/^[a-f0-9]{64}$/.test(v.fingerprint) ||
      !Number.isSafeInteger(v.until) || v.until<=now || v.until>now+86400 ||
      typeof v[provider]!=='string' || v[provider].length>240 ||
      !/^(?:[a-zA-Z0-9_-]+\/)*[a-zA-Z0-9_-]+\.py$/.test(v[provider])) return closed;
  return {sql:`OR ((p.id=? AND p.fingerprint=? AND p.cancel_requested_at IS NULL
    AND p.provider_result_json IS NULL AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
    AND json_extract(p.plan_json,'$.manifest.task')='evaluate'
    AND json_extract(p.plan_json,'$.provider_max_cost_microusd')=0
    AND json_type(p.plan_json,'$.paid_fallback_allowed')='false')
    AND (h.provider_state IN ('queued','pending') AND h.observed_at BETWEEN ? AND ?
      AND h.observed_at>=s.observed_at AND h.observed_at>=k.stopped_at AND h.observed_at>=t.stopped_at)
    AND EXISTS(SELECT 1 FROM training_plans q WHERE
      (q.id=? AND q.owner_id=p.owner_id AND q.id<>p.id AND q.dispatch_claimed_at IS NULL
       AND q.cancelled_at IS NULL AND q.cancel_requested_at IS NULL AND q.expires_at>?)
      AND (json_extract(q.plan_json,'$.provider')=?
       AND json_extract(q.plan_json,'$.execution_kind')='owner_selected_python'
       AND json_extract(q.plan_json,'$.repository')=json_extract(p.plan_json,'$.repository') COLLATE NOCASE
       AND json_extract(q.plan_json,'$.commit')=s.source_commit
       AND json_extract(q.plan_json,'$.manifest.entrypoint')<>json_extract(p.plan_json,'$.manifest.entrypoint')
       AND json_extract(q.plan_json,'$.manifest.entrypoint')=?)
      AND (json_extract(q.plan_json,'$.manifest.task')='evaluate'
       AND json_extract(q.plan_json,'$.manifest.outputs')='["metrics.json"]'
       AND json_type(q.plan_json,'$.checkpoint_source') IS NULL
       AND json_extract(q.plan_json,'$.experiment_overlay.lock_text')=?
       AND json_type(q.plan_json,'$.paid_fallback_allowed')='false'
       AND json_extract(q.plan_json,'$.runtime_seconds') BETWEEN 1 AND ?)
      AND NOT EXISTS (SELECT 1 FROM training_plans a WHERE a.owner_id=q.owner_id
        AND a.dispatch_claimed_at>=p.dispatch_claimed_at
        AND json_extract(a.plan_json,'$.provider')=json_extract(q.plan_json,'$.provider'))))`,
    args:[v.run,v.fingerprint,now-900,now,runId,now,provider,v[provider],NO_WHEELS,
      provider==='runpod_gpu'?120:30]};
}
