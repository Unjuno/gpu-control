import {kagglePhase,kaggleProgress,kaggleSummary,kagglePreparationSummary} from './kaggle_progress.js';
import {validTrainingToolArguments} from './training_input_contract.js';
import {reconcileKaggleCleanup} from './owner_kaggle_cleanup.js';
import {isolatedKaggleReply} from './kaggle_pending_history.js';
import { prepareTrainingPlan } from "./training_prepare.js";
import { resumePreparedPlan } from './training_prepared_plan.js';
import { observeOwnerHfQuota } from "./owner_hf_quota_observation.js";
import { previewTrainingPlan } from "./training_preview.js";
import { submitTrainingPlan } from "./training_submit.js";
import { loadApprovedTrainingPlan, loadApprovedTrainingResult, persistTrainingProviderObservation, persistTrainingTerminalResult, recordLegacyCleanupEvidence, trainingPlanState, RECOVERABLE_CHECKPOINT_FAILURES } from "./training_plan_state.js";
import { ownerTrainingExecutionConfig } from "./training_runtime_profile.js";
import { mapTrainingConfiguration } from "./map_training_configuration.js";
import { listTrainingSources, savedTrainingStatus, findOwnedTrainingSource, MAP_TRAINING_REPOSITORY, parseTrainingRepository, registerTrainingSource,
  resolvePublicDefaultBranchCommit, verifyGithubCommit } from "./training_source.js";
import { inspectTrainingSource } from "./training_inspection.js";
import { recordCancelledStageAdmission } from "./cancelled_stage_proof.js";
import { readOwnerKaggleChunk, readOwnerKaggleStatus, readOwnerKaggleOutput, reserveOwnerKaggleStatus, loadOwnerKagglePartialCheckpointContext,
  recordOwnerKaggleKernelObservation } from "./owner_kaggle_receipt.js";
import { cachePartialKaggleCheckpointPage } from './kaggle_partial_page.js';
import { KAGGLE_ARTIFACT_PAGE_BYTES } from './kaggle_cache_protocol.js';
import { MAX_EXPERIMENT_ARTIFACT_CHUNK_BYTES } from './artifact_transfer_policy.js';
import { recordOwnerKaggleStageRejection } from "./owner_kaggle_rejection.js";
import { restoreOwnerProviderOperation, reconcileOwnerProviderOperation, dispatchOwnerProviderOperation, ownerProviderBindingDigest } from "./owner_provider_dispatch.js";
import { senderDiagnostic, readKernelSenderDiagnostic, recordOwnerKagglePrecreateBlock, recordOwnerKaggleSandboxIntent, recordOwnerKaggleSandboxObservation } from "./owner_provider_claims.js";
import { recordOwnerKaggleStageReceipt, recordOwnerKaggleStageStop } from "./owner_kaggle_stage_receipt.js";
import { ownerKaggleAdmissionConfigured } from "./owner_kaggle_admission.js";
import { progressKaggleDatasetVerification } from "./owner_kaggle_verify_dispatch.js";
import { loadOwnerHfExecutionContext, recordUnsentHfEvaluation } from "./owner_hf_execution_context.js";
import { validateOwnerHfResult } from "./owner_hf_result.js";
import {confirmHfCleanup,hfObservationSummary,reconcileHfCleanup} from './owner_hf_cleanup.js';
import { canonicalJson } from "./canonical_json.js";
import { readOwnerRunpodArtifact, readOwnerRunpodCheckpoint } from './owner_runpod_artifact_read.js';
import { observeOwnerRunpodSubmission, cancelOwnerRunpodSubmission } from './owner_runpod_observe.js';
import { createOwnerRunpodStatusReader, createOwnerRunpodCancelSender } from './owner_runpod_status_transport.js';
import { persistOwnerRunpodResult, runpodOutputIssue } from './owner_runpod_result.js';
import { observeOwnerRunpodSource } from './owner_runpod_source_status.js';
import { progressOwnerRunpodDescription } from './owner_runpod_describe.js';
import { progressOwnerRunpodUpload } from './owner_runpod_upload.js';
import { submitUploadedOwnerRunpod } from './owner_runpod_submit_uploaded.js';
import {presentRunpodPreview} from './owner_runpod_preview.js';
import { describeOwnerRunpodQueue } from './owner_runpod_workers.js';
import { reconcileOwnerRunpodRelease } from './owner_runpod_release.js';
import { progressOwnerKaggleCheckpointExport } from './owner_kaggle_export_orchestrator.js';

const trainingTools = new Set([
  "training_checkpoint", "training_checkpoint_export", "training_artifact", "training_status", "training_cancel",
  "training_submit", "training_prepare", "training_preview", "training_list",
  "training_inspect", "training_register",
]);

export function isTrainingTool(name) {
  return trainingTools.has(name);
}

async function readKaggleTrainingChunk(name, args, local, approvedPlan, { env, owner, delegate }) {
  const selection = name === 'training_checkpoint' ? 'checkpoint' : args.artifact_id;
  const partial = name === 'training_checkpoint' && local.machine_state.state === 'cleanup_pending' &&
    local.machine_state.partial_result_reason === 'CHECKPOINT_EXCEEDS_READ_LIMIT' &&
    env.OWNER_KAGGLE_PARTIAL_CHECKPOINT_READ_ENABLED === 'true';
  const cached = partial && env.OWNER_KAGGLE_PARTIAL_CACHE_ENABLED === 'true';
  let chunk;
  if (cached) {
    // The page cache has no deployed expiration sweeper or monetary cap yet.
    // A flag alone must not leave indefinitely billed objects or dispatch
    // unbounded paid control calls. Keep this path closed until both exist.
    if (!cacheLifecycleEnforced()) throw new Error('CACHE_LIFECYCLE_NOT_READY');
    if (!Number.isSafeInteger(args.offset) || args.offset < 0 || !Number.isSafeInteger(args.max_bytes) ||
        args.max_bytes < 1 || args.max_bytes > MAX_EXPERIMENT_ARTIFACT_CHUNK_BYTES) throw new Error('INVALID_ARGUMENTS');
    const context = await loadOwnerKagglePartialCheckpointContext(env.DB, owner, args.run_id, Math.floor(Date.now()/1000));
    if (args.offset >= context.descriptor.size_bytes) throw new Error('INVALID_ARGUMENTS');
    const end = Math.min(args.offset + args.max_bytes, context.descriptor.size_bytes);
    const result = new Uint8Array(end - args.offset);
    for (let cursor=args.offset; cursor<end;) {
      const page=Math.floor(cursor/KAGGLE_ARTIFACT_PAGE_BYTES), start=page*KAGGLE_ARTIFACT_PAGE_BYTES;
      const cachedPage=await cachePartialKaggleCheckpointPage(env,owner,args.run_id,page,async (receipt,range) =>
        delegate(env,owner,name,{run_id:args.run_id,plan_fingerprint:local.machine_state.plan_fingerprint,
          approved_plan:approvedPlan,kaggle_receipt:receipt,...range}));
      const count=Math.min(end-cursor,cachedPage.bytes.length-(cursor-start));
      if (count < 1) throw new Error('CACHE_PAGE_INVALID');
      result.set(cachedPage.bytes.subarray(cursor-start,cursor-start+count),cursor-args.offset);
      cursor+=count;
    }
    chunk={offset:args.offset,next_offset:end,eof:end===context.descriptor.size_bytes,
      size_bytes:context.descriptor.size_bytes,sha256:context.descriptor.sha256,
      integrity:'unverified_until_full_file_sha256_matches',data:btoa(String.fromCharCode(...result))};
  } else chunk = await readOwnerKaggleChunk(env.DB, owner, args.run_id, selection,
    args.offset, args.max_bytes, Math.floor(Date.now() / 1000), async (receipt, range) =>
      delegate(env, owner, name, { run_id: args.run_id, plan_fingerprint: local.machine_state.plan_fingerprint,
        approved_plan: approvedPlan, kaggle_receipt: receipt, ...range }),
    env.OWNER_KAGGLE_OUTPUT_READ_ENABLED === 'true', {partial});
  return { schema_version: 2, status: 'ok',
    human_summary: (partial ? '大きなcheckpointの未検証の一部です。サイズとSHA-256はproviderの申告値で、全データの照合はまだ済んでいません。' :
      '成果物の一部です。全chunkを結合し、サイズとSHA-256を照合してください。') +
      (cached ? ' 資源解放は未確認です。キャッシュの新規取得にはproviderの制御処理と保存・通信の費用が発生する可能性があり、回数上限は金額上限ではありません。期限後の自動削除は未対応です。' :
        local.machine_state.cleanup_state === 'unknown'
        ? ' 資源解放は未確認です。この段階の読取は状態確認と合わせて全体で24時間60回まで、5秒間隔です。'
        : ''),
    machine_state: { run_id: args.run_id, ...chunk, cleanup_state: local.machine_state.cleanup_state,
      ...(name === 'training_checkpoint' ? { checkpoint_completeness: 'unknown' } : {}) },
    next_allowed_actions: chunk.eof ? [] : [name], blocking_reason: null };
}

// No scheduler/monetary accounting is connected to this cache yet. An
// environment flag is not evidence that expired objects will be removed.
function cacheLifecycleEnforced() { return false; }

function checkpointExportAdapter(env, owner, delegate) {
  return {
    start: request => delegate(env,owner,'training_submit',{...request,kaggle_export_start:true}),
    inspect: request => delegate(env,owner,'training_status',{...request,kaggle_export_inspect:true}),
    reconcile: (request,sandboxId) => delegate(env,owner,'training_status',{...request,kaggle_export_reconcile:sandboxId}),
  };
}

/** Route the owner training lifecycle behind one domain boundary. */
export async function handleTrainingTool(name, args, { env, owner, delegate, isConfigured, getSourceToken }) {
  const cleanupFlag=['reconcile_kaggle_cleanup','reconcile_hf_cleanup'].find(flag=>Object.hasOwn(args,flag));
  if (cleanupFlag && (name!=='training_status' || !validTrainingToolArguments(name,args,env)))
    throw new Error('INVALID_ARGUMENTS');
  // Never let a cross-chat lookup advance a job submitted by another client.
  if (name === 'training_status' && Object.hasOwn(args, 'resume_prepared'))
    return resumePreparedPlan(env,owner,args,isConfigured);
  // A history lookup must return before live checks, export or reconciliation.
  if (name === 'training_status' && Object.hasOwn(args, 'saved_only')) {
    if (args.saved_only !== true || Object.keys(args).length !== 2) throw new Error('INVALID_ARGUMENTS');
    return savedTrainingStatus(env, owner, args.run_id);
  }
  if (name === 'training_checkpoint_export') {
    if (env.OWNER_KAGGLE_EXPORT_RELEASE_ENABLED !== 'true' || !isConfigured(env))
      return {schema_version:2,status:'blocked',human_summary:'大きなcheckpointの保存経路はまだ利用できません。',
        machine_state:{run_id:args.run_id},next_allowed_actions:['training_status'],blocking_reason:'KAGGLE_EXPORT_UNAVAILABLE'};
    const adapter=checkpointExportAdapter(env,owner,delegate);
    const result=await progressOwnerKaggleCheckpointExport(env,owner,args.run_id,adapter);
    const state=result?.state;
    return {schema_version:2,status:state==='completed'?'ok':state==='blocked'?'blocked':'pending',
      human_summary:state==='completed'?'checkpointを非公開保存先へ固定revisionとSHA-256で保存しました。GPU資源の解放状態は別途確認してください。':
        state==='blocked'?'checkpoint保存の予算または状態を確認できません。':
        state==='uncertain'?'checkpoint保存の結果は未確認です。同じ転送を照合します。新たな転送は開始していません。':
        'checkpointの保存状況を確認中です。同じrunを再確認してください。',
      machine_state:{run_id:args.run_id,export_state:state,...(result?.artifact?{artifact:result.artifact}:{})},
      next_allowed_actions:['training_status'],
      blocking_reason:state==='blocked'?(result.reason || 'KAGGLE_EXPORT_UNAVAILABLE'):
        state==='uncertain'?'CHECKPOINT_EXPORT_OUTCOME_UNCONFIRMED':null};
  }
  if (name === "training_checkpoint") {
    const local = await trainingPlanState(env, owner, args.run_id);
    const failedRecovery = local.machine_state.state === "failed" &&
      (local.machine_state.execution_kind === "owner_selected_python"
        ? RECOVERABLE_CHECKPOINT_FAILURES.has(local.machine_state.failure_code)
        : local.machine_state.failure_code === "TRAINING_RUNTIME_LIMIT");
    const partialCheckpoint = local.machine_state.state === 'cleanup_pending' &&
      local.machine_state.partial_result_reason === 'CHECKPOINT_EXCEEDS_READ_LIMIT' &&
      env.OWNER_KAGGLE_OUTPUT_READ_ENABLED === 'true' && env.OWNER_KAGGLE_PARTIAL_CHECKPOINT_READ_ENABLED === 'true';
    if (!["dispatching", "succeeded", "completed_gpu_unverified"].includes(local.machine_state.state) && !failedRecovery && !partialCheckpoint) {
      throw new Error("RESULT_NOT_READY");
    }
    const approvedPlan = await loadApprovedTrainingPlan(env.DB, owner, args.run_id,
      local.machine_state.plan_fingerprint);
    if (approvedPlan.provider === 'kaggle' && approvedPlan.execution_kind === 'owner_selected_python') {
      return readKaggleTrainingChunk(name, args, local, approvedPlan, { env, owner, delegate });
    }
    if (partialCheckpoint) throw new Error('RESULT_NOT_READY');
    // The generic artifact delegate is the Modal route. An owner-selected HF
    // run must not be sent there while its own bound artifact reader is absent.
    if (approvedPlan.provider === 'huggingface_space' && approvedPlan.execution_kind === 'owner_selected_python') {
      throw new Error('HF_ARTIFACT_READBACK_UNAVAILABLE');
    }
    if (approvedPlan.provider === 'runpod_gpu' && approvedPlan.execution_kind === 'owner_selected_python') {
      return readOwnerRunpodCheckpoint(env,owner,args);
    }
    const approvedResult = await loadApprovedTrainingResult(env.DB, owner, args.run_id,
      local.machine_state.plan_fingerprint, approvedPlan);
    const remote = await delegate(env, owner, name, {
      ...args, plan_fingerprint: local.machine_state.plan_fingerprint, approved_plan: approvedPlan,
      approved_result: approvedResult,
    });
    if (["not_found", "uncertain", "checkpoint_not_ready"].includes(remote?.state)) throw new Error("RESULT_NOT_READY");
    if (remote?.state !== "succeeded" || !remote.checkpoint_chunk) throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
    return { schema_version: 2, status: "ok", human_summary: "checkpointの一部です。部分保存の可能性があり、読み込みや再開は未検証です。全chunkを結合してSHA-256を照合してください。",
      machine_state: { run_id: args.run_id, ...remote.checkpoint_chunk,
        integrity: "unverified_until_full_file_sha256_matches", checkpoint_completeness: "unknown" },
      next_allowed_actions: remote.checkpoint_chunk.eof ? [] : ["training_checkpoint"], blocking_reason: null };
  }
  if (name === "training_artifact") {
    const local = await trainingPlanState(env, owner, args.run_id);
    if (!["dispatching", "succeeded", "completed_gpu_unverified"].includes(local.machine_state.state)) {
      throw new Error("RESULT_NOT_READY");
    }
    const approvedPlan = await loadApprovedTrainingPlan(env.DB, owner, args.run_id,
      local.machine_state.plan_fingerprint);
    if (approvedPlan.provider === 'kaggle' && approvedPlan.execution_kind === 'owner_selected_python') {
      return readKaggleTrainingChunk(name, args, local, approvedPlan, { env, owner, delegate });
    }
    if (approvedPlan.provider === 'huggingface_space' && approvedPlan.execution_kind === 'owner_selected_python') {
      throw new Error('HF_ARTIFACT_READBACK_UNAVAILABLE');
    }
    if (approvedPlan.provider === 'runpod_gpu' && approvedPlan.execution_kind === 'owner_selected_python') {
      return readOwnerRunpodArtifact(env,owner,args);
    }
    const approvedResult = await loadApprovedTrainingResult(env.DB, owner, args.run_id,
      local.machine_state.plan_fingerprint, approvedPlan);
    const remote = await delegate(env, owner, name, {
      ...args, plan_fingerprint: local.machine_state.plan_fingerprint, approved_plan: approvedPlan,
      approved_result: approvedResult,
    });
    if (["not_found", "uncertain", "artifact_not_ready"].includes(remote?.state)) throw new Error("RESULT_NOT_READY");
    if (remote?.state !== "succeeded" || !remote.artifact_chunk) throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
    return { schema_version: 2, status: "ok", human_summary: "宣言済み成果物の一部です。全chunkを結合してSHA-256を照合してください。",
      machine_state: { run_id: args.run_id, ...remote.artifact_chunk,
        integrity: "unverified_until_full_file_sha256_matches" },
      next_allowed_actions: remote.artifact_chunk.eof ? [] : ["training_artifact"], blocking_reason: null };
  }
  if (name === "training_status" || name === "training_cancel") {
    if (name === "training_cancel") {
      const existing = await trainingPlanState(env, owner, args.run_id, false, isConfigured);
      const isolated=await isolatedKaggleReply(env,owner,existing);
      if (isolated) return {...isolated,blocking_reason:'PROVIDER_CANCEL_UNSUPPORTED',
        human_summary:'この経路ではKaggleの中止操作はできません。'+isolated.human_summary};
      if (existing.machine_state.cleanup_state !== 'not_required') {
        const plan = await loadApprovedTrainingPlan(env.DB, owner, args.run_id, existing.machine_state.plan_fingerprint);
        if (plan.provider === 'kaggle' && plan.execution_kind === 'owner_selected_python') return {
          ...existing, status: 'blocked', human_summary: '投入済みKaggle実験の中止はこの経路ではサポートされていません。状態を確認します。',
          next_allowed_actions: ['training_status'], blocking_reason: 'PROVIDER_CANCEL_UNSUPPORTED' };
        if (plan.provider === 'huggingface_space' && plan.execution_kind === 'owner_selected_python') return {
          ...existing, status:'blocked', human_summary:'投入済みZeroGPU評価の中止はこの経路では未対応です。状態を確認します。',
          next_allowed_actions:['training_status'],blocking_reason:'PROVIDER_CANCEL_UNSUPPORTED' };
        if (plan.provider === 'runpod_gpu' && plan.execution_kind === 'owner_selected_python' &&
            (existing.machine_state.provider_terminal_state ||
              ['completed_gpu_unverified','failed','cancelled'].includes(existing.machine_state.state)))
          return {...existing,human_summary:'RunPodジョブは既に終端です。新たな中止要求は出していません。'+existing.human_summary,
            next_allowed_actions:existing.machine_state.cleanup_state==='confirmed' ? existing.next_allowed_actions :
              [...new Set(['training_status',...existing.next_allowed_actions])]};
      }
    }
    const target=cleanupFlag==='reconcile_kaggle_cleanup' ? 'kaggle' : cleanupFlag ? 'huggingface_space' : null;
    const local = await trainingPlanState(env, owner, args.run_id, name === "training_cancel", isConfigured, target);
    if (local.blocking_reason==='CLEANUP_TARGET_MISMATCH') return local;
    // Do this before any adapter, checkpoint export, credential or budget
    // operation. Old clients may ignore an updated training_list hint.
    if (name==='training_status') {
      const recovery=await isolatedKaggleReply(env,owner,local);
      if (recovery) return recovery;
      if (target==='kaggle') return reconcileKaggleCleanup(env,owner,local,delegate,isConfigured,trainingPlanState);
      if (target==='huggingface_space') return reconcileHfCleanup(env,owner,local,delegate,isConfigured,trainingPlanState);
      if (local.machine_state.result_source==='saved_kaggle_output') return local;
    }
    if (name === 'training_status' && env.OWNER_KAGGLE_EXPORT_RELEASE_ENABLED === 'true' && isConfigured(env)) {
      const exported = await progressOwnerKaggleCheckpointExport(env,owner,args.run_id,
        checkpointExportAdapter(env,owner,delegate),{allowStart:false});
      if (exported.state==='uncertain') {
        // A lost export response must not indefinitely freeze independent
        // provider-state and cleanup reconciliation for the training run.
        let training=local;
        try { training=await handleTrainingTool(name,args,{env:{...env,OWNER_KAGGLE_EXPORT_RELEASE_ENABLED:'false'},
          owner,delegate,isConfigured,getSourceToken}); } catch { /* Preserve the last durable training state. */ }
        return {...training,human_summary:'checkpoint保存の結果は未確認です。同じ転送を照合します。学習とcleanupの状態も引き続き確認します。',
          machine_state:{...training.machine_state,checkpoint_export_state:'uncertain'},
          next_allowed_actions:['training_status'],blocking_reason:'CHECKPOINT_EXPORT_OUTCOME_UNCONFIRMED'};
      }
      if (exported.state !== 'not_started') return {...local,
        human_summary:exported.state==='completed'?'checkpointを非公開保存先へ保存しました。GPU資源の解放状態は別途確認してください。':
          'checkpointの保存状態を確認中です。GPU資源の解放は未確認です。',
        machine_state:{...local.machine_state,checkpoint_export_state:exported.state,
          ...(exported.artifact?{checkpoint_export:exported.artifact}:{})},
        next_allowed_actions:['training_status']};
    }
    const reconcilableStates = new Set(["dispatching", "staging", "running", "cleanup_pending",
      "cancel_requested", "uncertain", "succeeded", "completed_gpu_unverified", "failed", "cancelled"]);
    if (local.machine_state.cleanup_state === "not_required" || !reconcilableStates.has(local.machine_state.state) ||
        (local.machine_state.state !== "dispatching" && local.machine_state.cleanup_state === "confirmed")) return local;
    const approvedPlan = await loadApprovedTrainingPlan(env.DB, owner, args.run_id,
      local.machine_state.plan_fingerprint);
    if (approvedPlan.provider === 'runpod_gpu' && approvedPlan.execution_kind === 'owner_selected_python') {
      if (name==='training_status' && env.OWNER_RUNPOD_SOURCE_STATUS_ENABLED==='true' &&
          local.machine_state.cancel_requested_at===null && ['dispatching','staging','uncertain'].includes(local.machine_state.state)) {
        try {
          const claim=await env.DB.prepare(`SELECT plan_id FROM owner_runpod_execution_claims
            WHERE plan_id=? AND owner_id=? AND plan_fingerprint=?`)
            .bind(args.run_id,owner,local.machine_state.plan_fingerprint).first();
          if (claim && env.OWNER_RUNPOD_UPLOAD_ENABLED==='true' && env.OWNER_RUNPOD_RELEASE_ENABLED==='true') {
            const sent=await env.DB.prepare(`SELECT plan_id FROM owner_runpod_submissions
              WHERE plan_id=? AND owner_id=? AND plan_fingerprint=?`)
              .bind(args.run_id,owner,local.machine_state.plan_fingerprint).first();
            if (!sent) {
              const upload=await progressOwnerRunpodUpload(env,{owner,runId:args.run_id,
                planFingerprint:local.machine_state.plan_fingerprint,delegate,now:Math.floor(Date.now()/1000)});
              let submission=null;
              if (upload.state==='uploaded' && env.OWNER_RUNPOD_GPU_SUBMIT_ENABLED==='true')
                submission=await submitUploadedOwnerRunpod(env,{owner,runId:args.run_id,
                  planFingerprint:local.machine_state.plan_fingerprint,now:Math.floor(Date.now()/1000)});
              return {...local,status:upload.state==='uncertain'?'blocked':'pending',
                human_summary:submission?.state==='accepted' ? 'RunPodにGPUジョブを提出しました。実行結果と資源解放を確認します。'
                  : submission?.state==='uncertain' ? 'GPUジョブの提出結果は未確認です。同じ実験を照合します。'
                  : submission ? 'GPUジョブの提出条件を確認できません。新しいジョブは作成していません。'
                  : upload.state==='uploaded' ? '実行入力を保存しました。GPUジョブはまだ開始していません。'
                  : upload.state==='uploading' ? '実行入力を安全な保存先へ転送しています。GPUジョブはまだ開始していません。'
                  : '入力転送の状態は未確認です。同じ実験を照合してください。',
                machine_state:{...local.machine_state,input_upload:upload.state,...(submission?{submission_state:submission.state}:{}),cleanup_state:'unknown'},
                next_allowed_actions:['training_status'],blocking_reason:upload.state==='uncertain'?'INPUT_UPLOAD_UNCONFIRMED'
                  : submission?.state==='uncertain'?'SUBMISSION_OUTCOME_UNCONFIRMED'
                  : submission && submission.state!=='accepted'?'RUNPOD_SUBMIT_UNAVAILABLE':null};
            }
          }
          if (!claim) {
            const source=await observeOwnerRunpodSource(env,{owner,runId:args.run_id,
              planFingerprint:local.machine_state.plan_fingerprint,delegate,now:Math.floor(Date.now()/1000)});
            if (source.state==='blocked')
              return trainingPlanState(env,owner,args.run_id,false,isConfigured);
            let inputState=null;
            if (source.state==='source_ready' && env.OWNER_RUNPOD_DESCRIBE_ENABLED==='true' &&
                env.OWNER_RUNPOD_RELEASE_ENABLED==='true') {
              try {inputState=(await progressOwnerRunpodDescription(env,{owner,runId:args.run_id,
                planFingerprint:local.machine_state.plan_fingerprint,delegate,now:Math.floor(Date.now()/1000)})).state;}
              catch {inputState='uncertain';}
            }
            let uploadState=null;
            if (inputState==='described' && env.OWNER_RUNPOD_UPLOAD_ENABLED==='true') {
              try {uploadState=(await progressOwnerRunpodUpload(env,{owner,runId:args.run_id,
                planFingerprint:local.machine_state.plan_fingerprint,delegate,now:Math.floor(Date.now()/1000)})).state;}
              catch {uploadState='uncertain';}
            }
            let submission=null;
            if (uploadState==='uploaded' && env.OWNER_RUNPOD_GPU_SUBMIT_ENABLED==='true') {
              try {submission=await submitUploadedOwnerRunpod(env,{owner,runId:args.run_id,
                planFingerprint:local.machine_state.plan_fingerprint,now:Math.floor(Date.now()/1000)});}
              catch {submission={state:'unavailable'};}
            }
            return {...local,status:source.state==='uncertain'?'blocked':'pending',
              human_summary:submission?.state==='accepted' ? 'RunPodにGPUジョブを提出しました。実行結果と資源解放を確認します。'
                : submission?.state==='uncertain' ? 'GPUジョブの提出結果は未確認です。同じ実験を照合します。'
                : submission ? 'GPUジョブの提出条件を確認できません。新しいジョブは作成していません。'
                : uploadState==='uploading' ? '実行入力を安全な保存先へ転送しています。GPUジョブはまだ開始していません。'
                : uploadState==='uploaded' ? '実行入力を保存しました。GPUジョブはまだ開始していません。'
                : uploadState==='uncertain' ? '入力転送の状態は未確認です。同じ実験を照合してください。'
                : inputState==='describing' ? 'RunPod向けの実行入力を確認しています。GPU実行はまだ開始していません。'
                : inputState==='described' ? 'RunPod向けの実行入力を確認しました。GPU実行と資源解放はまだ確認されていません。'
                : inputState==='uncertain' ? '実行入力の確認状態は未確定です。同じ実験を照合してください。'
                : source.state==='source_ready' ? 'RunPod向けのソース準備が完了しました。GPU実行と資源解放はまだ確認されていません。'
                : source.state==='staging' ? 'RunPod向けのソースを準備しています。GPU実行はまだ開始していません。'
                : 'ソース準備の状態は未確認です。同じ実験を照合してください。',
              machine_state:{...local.machine_state,source_stage:source.state,...(inputState?{input_stage:inputState}:{}),
                ...(uploadState?{input_upload:uploadState}:{}),...(submission?{submission_state:submission.state}:{}),cleanup_state:'unknown'},
              next_allowed_actions:['training_status'],blocking_reason:source.state==='uncertain'?'SOURCE_STAGE_UNCONFIRMED'
                : inputState==='uncertain'?'INPUT_STAGE_UNCONFIRMED':uploadState==='uncertain'?'INPUT_UPLOAD_UNCONFIRMED'
                : submission?.state==='uncertain'?'SUBMISSION_OUTCOME_UNCONFIRMED'
                : submission && submission.state!=='accepted'?'RUNPOD_SUBMIT_UNAVAILABLE':null};
          }
        } catch { /* Preserve the durable state if source readback cannot be trusted. */ }
      }
      // Never turn an unverified completed output into a failure just to
      // finish cleanup. The result reader below must validate that output.
      if (name==='training_status' && (['completed_gpu_unverified','failed','cancelled'].includes(local.machine_state.state) ||
          ['cancelled','failed','timed_out'].includes(local.machine_state.provider_terminal_state))) {
        const release=await reconcileOwnerRunpodRelease(env,{owner,runId:args.run_id,
          planFingerprint:local.machine_state.plan_fingerprint});
        const saved=await trainingPlanState(env,owner,args.run_id,false,isConfigured);
        if (saved.machine_state.cleanup_state==='confirmed') return saved;
        const actions=saved.next_allowed_actions.filter(x=>x!=='training_status');
        const wait=Number.isSafeInteger(release.next_check_at);
        return {...saved,human_summary:saved.human_summary+(wait
          ? ' ジョブの終了と稼働ワーカー数ゼロを1回確認しました。指定時刻以降に同じ実験をもう一度確認します。'
          : release.compute==='confirmed'?' 計算資源は解放済みです。一時入力の削除が未確認です。'
          : (release.queue?describeOwnerRunpodQueue(release.queue):'')+' RunPodの解放は未確認です。再送しないでください。'),
          machine_state:{...saved.machine_state,compute_cleanup_state:release.compute,input_cleanup_state:release.inputs,
            ...(release.queue?{owner_endpoint_queue:release.queue}:{}),
            ...(wait?{next_check_at:release.next_check_at}:{}),resubmit_allowed:false},
          next_allowed_actions:['training_status',...actions],blocking_reason:release.reason||null};
      }
      if (name === 'training_status' && local.machine_state.provider_terminal_state &&
          !(local.machine_state.provider_terminal_state==='completed' && env.OWNER_RUNPOD_RESULT_READ_ENABLED==='true')) {
        return {...local,human_summary:'RunPodジョブの終端を記録済みです。結果と資源解放は未確認です。',
          machine_state:{...local.machine_state,cleanup_state:'unknown'},next_allowed_actions:['training_status']};
      }
      if (name === 'training_cancel' && env.OWNER_RUNPOD_CANCEL_ENABLED === 'true' &&
          local.machine_state.cancel_requested_at !== null && !local.machine_state.provider_terminal_state) {
        try {
          const cancelled=await cancelOwnerRunpodSubmission(env.DB,{owner,runId:args.run_id,
            planFingerprint:local.machine_state.plan_fingerprint,cancelJob:createOwnerRunpodCancelSender(env)});
          if (cancelled.provider_terminal_state==='cancelled' &&
              await persistTrainingProviderObservation(env.DB,owner,args.run_id,local.machine_state.plan_fingerprint,
                {state:'cleanup_pending',provider_terminal_state:'cancelled',observed_at:Math.floor(Date.now()/1000)})) {
            const saved=await trainingPlanState(env,owner,args.run_id,false,isConfigured);
            return {...saved,human_summary:'RunPodはジョブの中止を受け付けました。資源解放は未確認です。',
              machine_state:{...saved.machine_state,cleanup_state:'unknown'},next_allowed_actions:['training_status'],blocking_reason:null};
          }
        } catch { /* Cancellation intent remains durable when outcome is uncertain. */ }
      }
      if (name === 'training_status' && env.OWNER_RUNPOD_STATUS_ENABLED === 'true' &&
          (['dispatching','staging','running','uncertain','cancel_requested'].includes(local.machine_state.state) ||
            local.machine_state.state==='cleanup_pending' && local.machine_state.provider_terminal_state==='completed' &&
              env.OWNER_RUNPOD_RESULT_READ_ENABLED==='true')) {
        try {
          const readStatus=createOwnerRunpodStatusReader(env);let providerJob;
          const observed=await observeOwnerRunpodSubmission(env.DB,{owner,runId:args.run_id,
            planFingerprint:local.machine_state.plan_fingerprint,getStatus:async (...args)=>{
              providerJob=await readStatus(...args);return providerJob;}});
          const state=observed.state==='queued' ? 'staging' : observed.state==='not_found' ? 'uncertain' : observed.state;
          if (observed.provider_terminal_state==='completed' && env.OWNER_RUNPOD_RESULT_READ_ENABLED==='true') {
            let persisted=false;
            try {persisted=await persistOwnerRunpodResult(env,{owner,runId:args.run_id,
              planFingerprint:local.machine_state.plan_fingerprint,job:providerJob});} catch { /* Output remains unverified. */ }
            // Use the same verified observation and release state on first read and recovery.
            if (persisted) return await trainingPlanState(env,owner,args.run_id,false,isConfigured);
          }
          if (['staging','running','cleanup_pending','uncertain'].includes(state) &&
              await persistTrainingProviderObservation(env.DB,owner,args.run_id,local.machine_state.plan_fingerprint,
                {state,observed_at:Math.floor(Date.now()/1000),
                  ...(state==='cleanup_pending' ? {provider_terminal_state:observed.provider_terminal_state} : {})})) {
            const saved=await trainingPlanState(env,owner,args.run_id,false,isConfigured);
            if (observed.provider_terminal_state==='completed' && env.OWNER_RUNPOD_RESULT_READ_ENABLED==='true') {
              const issue=runpodOutputIssue(providerJob?.output);
              return {...saved,human_summary:'RunPodの処理は終了しました。結果を確認できません。'+issue+'。解放未確認。再送しないでください。',
                machine_state:{...saved.machine_state,worker_issue:issue,cleanup_state:'unknown',resubmit_allowed:false},
                next_allowed_actions:['training_status'],blocking_reason:issue};
            }
            return {...saved,human_summary:state==='cleanup_pending'
              ? 'RunPodジョブは終端です。結果と資源解放は未確認です。'
              : saved.machine_state.cancel_requested_at !== null ? '中止要求済みです。RunPodジョブと資源解放の確認を続けます。'
              : state==='uncertain' ? 'RunPodの状態は未確認です。同じ実行を照合してください。'
              : 'RunPodジョブの現在の状態です。',
              machine_state:{...saved.machine_state,cleanup_state:'unknown'},next_allowed_actions:['training_status'],
              blocking_reason:state==='uncertain' ? 'SUBMISSION_OUTCOME_UNCONFIRMED' : null};
          }
        } catch { /* Preserve the durable state on configuration or read failure. */ }
      }
      // Never fall through to the generic Modal transport, and never infer a
      // cancellation or confirmed cleanup from an unavailable RunPod reader.
      return { ...local, status:'blocked',
        human_summary:name === 'training_cancel'
          ? '中止要求を記録しました。RunPodへの中止と資源解放はまだ確認できません。'
          : 'RunPodのこの実行の状態はまだ照合できません。資源解放も未確認です。',
        machine_state:{...local.machine_state,cleanup_state:'unknown'},
        next_allowed_actions:['training_status'],blocking_reason:'OWNER_RUNPOD_STATUS_NOT_CONNECTED' };
    }
    if (approvedPlan.provider === 'huggingface_space' && approvedPlan.execution_kind === 'owner_selected_python') {
      // Only the bound result journal is readable here. Never send an HF
      // request to the generic Modal route or infer cleanup from its response.
      let context = null;
      try { context = await loadOwnerHfExecutionContext(env.DB,owner,args.run_id,local.machine_state.plan_fingerprint); }
      catch { /* Missing or invalid authorization remains unavailable. */ }
      if (context && ['completed_gpu_unverified','failed'].includes(local.machine_state.state) &&
          /^[a-f0-9]{64}$/.test(local.machine_state.report_sha256 || '')) {
        return {...local,status:'ok',machine_state:{...local.machine_state,cleanup_state:'unknown'},
          next_allowed_actions:[],human_summary:'保存済みの評価結果です。'+hfObservationSummary(local.machine_state)};
      }
      if (context && env.OWNER_HF_RESULT_READ_ENABLED === 'true') {
        try {
          const {release_proof,...receipt}=await delegate(env,owner,'training_status',{run_id:args.run_id,
            plan_fingerprint:context.plan_fingerprint,approved_plan:context.approved_plan,
            saved_plan_json:context.saved_plan_json,owner_hf_result_request:{}});
          if (release_proof===undefined &&
              await recordUnsentHfEvaluation(env.DB,context,receipt,Math.floor(Date.now()/1000)))
            return trainingPlanState(env,owner,args.run_id,false,isConfigured);
          if (receipt?.state==='unknown' && receipt.reason==='HF_RESULT_NOT_OBSERVED' &&
              Object.keys(receipt).length===2) return {...local,status:'pending',
            human_summary:'ZeroGPU評価の保存済み結果が見つかりません。実行状態と資源解放は未確認です。再投入せず同じ実験を追跡してください。',
            machine_state:{...local.machine_state,cleanup_state:'unknown',resubmit_allowed:false},
            next_allowed_actions:['training_status'],blocking_reason:'HF_RESULT_NOT_OBSERVED'};
          const result=await validateOwnerHfResult(context,receipt);
          if (!await persistTrainingTerminalResult(env.DB,owner,args.run_id,context.plan_fingerprint,result,
              Math.floor(Date.now()/1000),{allowHfEvaluation:true,expectedPlanJson:context.saved_plan_json}))
            throw new Error('HF_RESULT_PERSIST_FAILED');
          await confirmHfCleanup(env,owner,args.run_id,context.plan_fingerprint,release_proof,Math.floor(Date.now()/1000));
          const saved=await trainingPlanState(env,owner,args.run_id,false,isConfigured);
          return {...saved, next_allowed_actions:[],
            human_summary:'評価結果を保存しました。'+hfObservationSummary(saved.machine_state)};
        } catch { /* Preserve the existing result and do not retry a submission. */ }
      }
      return { ...local, status:'blocked',
        human_summary:context ? 'この評価のZeroGPU結果を確認できません。' : 'この評価の実行許可と保存済み計画の一致を確認できません。',
        machine_state:{...local.machine_state,cleanup_state:'unknown'},next_allowed_actions:['training_status'],
        blocking_reason:context ? (env.OWNER_HF_RESULT_READ_ENABLED === 'true' ? 'HF_RESULT_READBACK_UNAVAILABLE' : 'OWNER_HF_EXECUTION_NOT_CONNECTED') : 'HF_EXECUTION_BINDING_INVALID' };
    }
    // A control Sandbox intent is persisted before each create call. Reconcile
    // it by deterministic name before reporting or releasing any cleanup.
    if (name === 'training_status' && approvedPlan.provider === 'kaggle' &&
        approvedPlan.execution_kind === 'owner_selected_python') {
      let sandboxRow = null, trackingTableAvailable = true;
      try {
        sandboxRow = await env.DB.prepare(`SELECT operation,binding_sha256,sandbox_id FROM owner_kaggle_sandboxes
          WHERE plan_id=? AND owner_id=? AND fingerprint=? AND stopped_at IS NULL AND not_created_at IS NULL
          ORDER BY CASE operation WHEN 'kaggle_dataset_create' THEN 0 ELSE 1 END LIMIT 1`)
          .bind(args.run_id,owner,local.machine_state.plan_fingerprint).first();
      } catch (error) {
        // Schema-only migration is applied before this Worker is deployed.
        // A missing legacy table cannot contain a tracked intent; any other
        // database failure must not allow cleanup to be inferred.
        if (!/no such table: (?:main\.)?owner_kaggle_sandboxes/i.test(String(error?.message || '')))
          return { ...local, machine_state: { ...local.machine_state, cleanup_state:'unknown' },
            next_allowed_actions:['training_status'], blocking_reason:'SANDBOX_STATE_UNCONFIRMED' };
        trackingTableAvailable = false;
      }
      if (!sandboxRow) {
        let legacy;
        try {
          const absence = trackingTableAvailable
            ? `AND NOT EXISTS (SELECT 1 FROM owner_kaggle_sandboxes s WHERE s.plan_id=c.plan_id
                 AND s.owner_id=c.owner_id AND s.fingerprint=c.fingerprint AND s.operation=c.operation)` : '';
          legacy = await env.DB.prepare(`SELECT c.operation FROM owner_provider_operation_claims c
            WHERE c.plan_id=? AND c.owner_id=? AND c.fingerprint=? AND c.state='sending' ${absence}
            ORDER BY CASE c.operation WHEN 'kaggle_dataset_create' THEN 0 ELSE 1 END LIMIT 1`)
            .bind(args.run_id,owner,local.machine_state.plan_fingerprint).first();
        } catch {
          return { ...local, machine_state: { ...local.machine_state, cleanup_state:'unknown' },
            next_allowed_actions:['training_status'], blocking_reason:'SANDBOX_STATE_UNCONFIRMED' };
        }
        if (legacy) return { ...local,
          human_summary:(legacy.operation==='kaggle_dataset_create'?'KaggleのDataset':'KaggleのNotebook')+
            'の送信記録が不完全なため、送信用Sandboxの停止と資源解放は未確認です。再送せず同じ実験を調査してください。',
          machine_state:{...local.machine_state,state:'uncertain',cleanup_state:'unknown',
            phase:legacy.operation === 'kaggle_dataset_create' ? 'dataset_unconfirmed' : 'kernel_unconfirmed',
            control_sandbox:{operation:legacy.operation,state:'unknown',tracking:'legacy_untracked'}},
          next_allowed_actions:['training_status'], blocking_reason:'SANDBOX_LEGACY_TRACKING_UNCONFIRMED' };
      }
      if (sandboxRow) {
        let state = 'unknown', sandboxId = null, diagnostic = {};
        try {
          const saved = await restoreOwnerProviderOperation(env.DB,owner,args.run_id,local.machine_state.plan_fingerprint,
            sandboxRow.operation,Math.floor(Date.now()/1000));
          if (!saved || saved.identity.bindingSha256 !== sandboxRow.binding_sha256) throw new Error('SANDBOX_BINDING_INVALID');
          await reserveOwnerKaggleStatus(env.DB,Math.floor(Date.now()/1000));
          const observed = await delegate(env,owner,'training_status',{run_id:args.run_id,
            plan_fingerprint:local.machine_state.plan_fingerprint,approved_plan:approvedPlan,
            kaggle_sandbox_receipt:{owner,run_id:args.run_id,fingerprint:local.machine_state.plan_fingerprint,
              operation:sandboxRow.operation,binding_sha256:sandboxRow.binding_sha256}});
          if (observed?.state === 'precreate_blocked' &&
              await recordOwnerKagglePrecreateBlock(env.DB,saved.identity,observed,Math.floor(Date.now()/1000)))
            state='not_created';
          if (observed && ['running','stopped'].includes(observed.state) &&
              typeof observed.sandbox_id === 'string' && /^sb-[A-Za-z0-9]{8,128}$/.test(observed.sandbox_id) &&
              (!sandboxRow.sandbox_id || sandboxRow.sandbox_id === observed.sandbox_id) &&
              await recordOwnerKaggleSandboxObservation(env.DB,saved.identity,observed.sandbox_id,observed.state === 'stopped',Math.floor(Date.now()/1000),observed)) {
            state=observed.state; sandboxId=observed.sandbox_id;
            if (state==='stopped' && sandboxRow.operation==='kaggle_kernel_push')
              diagnostic=senderDiagnostic(observed) || {};
          }
        } catch { /* Unknown is not proof of absence or cleanup. */ }
        const senderNotice = describeSender(diagnostic.sender_stage);
        return { ...local, human_summary: state === 'not_created'
          ? 'この送信用Sandboxは作成されませんでした。先行する資源と予算の状態は引き続き確認が必要です。'
          : state === 'stopped'
          ? (senderNotice || '') + '送信用Sandboxの停止を確認しました。再投入せず、次の状態確認で実験本体を照合します。'
          : '送信用Sandboxの状態を確認中です。停止を確認するまでcleanupは未確定です。',
          machine_state: { ...local.machine_state, cleanup_state:'unknown',
            control_sandbox: { operation:sandboxRow.operation, state, ...diagnostic, ...(sandboxId ? {sandbox_id:sandboxId} : {}) } },
          next_allowed_actions:['training_status'], blocking_reason:state === 'not_created' ? 'SENDER_NOT_CREATED' : state === 'unknown' ? 'SANDBOX_STATE_UNCONFIRMED' : null };
      }
    }
    // Refresh the provider cancellation intent even if its shorter-lived
    // journal expired. A later status must never advance a cancelled run.
    const delegateName = local.machine_state.cancel_requested_at !== null ? "training_cancel" : name;
    let remote;
    let stageObservation = false;
    let datasetObservation = false;
    let kagglePhaseDetermined = false;
    let kaggleOutputAttempted = false;
    let kaggleStatusRead = false;
    if (approvedPlan.provider === 'kaggle' && approvedPlan.execution_kind === 'owner_selected_python') {
      try {
        const now = Math.floor(Date.now() / 1000);
        // A sending kernel must never fall back or trigger a second push.
        // A claimed-but-unsent kernel can only resume against its verified
        // Dataset and fresh readiness, quote and budget checks below.
        const kernel = await env.DB.prepare(`SELECT state FROM owner_provider_operation_claims
          WHERE plan_id=? AND owner_id=? AND fingerprint=? AND operation='kaggle_kernel_push'`)
          .bind(args.run_id, owner, local.machine_state.plan_fingerprint).first();
        kagglePhaseDetermined = true;
        if (kernel && (kernel.state !== 'claimed' || !ownerKaggleAdmissionConfigured(env))) {
          if (kernel.state === 'preflight_blocked') return { ...local, status:'blocked',
            human_summary:'kernel送信用Sandboxは作成されませんでした。先行資源と予算の状態は未確認です。',
            machine_state:{...local.machine_state,cleanup_state:'unknown'},next_allowed_actions:['training_status'],
            blocking_reason:'SENDER_NOT_CREATED' };
          if (kernel.state === 'completed' && local.machine_state.state === 'cleanup_pending' &&
              !(local.machine_state.partial_result_reason === 'CHECKPOINT_EXCEEDS_READ_LIMIT' &&
                /^[a-f0-9]{64}$/.test(local.machine_state.checkpoint_reported_sha256 || '')) &&
              env.OWNER_KAGGLE_OUTPUT_READ_ENABLED === 'true') {
            kaggleOutputAttempted = true;
            remote = await readOwnerKaggleOutput(env.DB, owner, args.run_id, now,
              (receipt) => delegate(env, owner, 'training_status', { run_id: args.run_id,
                plan_fingerprint: local.machine_state.plan_fingerprint, approved_plan: approvedPlan, kaggle_output_receipt: receipt }));
          } else {
            remote = await readOwnerKaggleStatus(env.DB, owner, args.run_id, now,
              (receipt) => delegate(env, owner, 'training_status', { run_id: args.run_id,
                plan_fingerprint: local.machine_state.plan_fingerprint, approved_plan: approvedPlan, kaggle_status_receipt: receipt }));
            kaggleStatusRead = true;
          }
          if (kernel.state === 'sending') {
            const saved = await restoreOwnerProviderOperation(env.DB, owner, args.run_id,
              local.machine_state.plan_fingerprint, 'kaggle_kernel_push', now);
            if (!saved || saved.state !== 'sending') throw new Error('OWNER_PROVIDER_BINDING_INVALID');
            // The status reader verified the exact private kernel and fixed
            // runner hash. This establishes kernel identity, not the mounted
            // Dataset version or GPU usage; those remain explicitly unverified.
            const observed = await reconcileOwnerProviderOperation(env.DB, saved.identity, saved.descriptor, async () => ({
              state: 'submitted', kernel_id: saved.descriptor.resource, dataset_id: saved.descriptor.dataset_id,
              runner_sha256: saved.descriptor.runner_sha256, version: 1, private: true, binding_verified: true }));
            if (observed.state !== 'completed') remote = { state: 'uncertain' };
          }
          if (kaggleStatusRead && remote?.state !== 'uncertain' && env.OWNER_KAGGLE_STOPPED_FENCE_ENABLED === 'true')
            await recordOwnerKaggleKernelObservation(env.DB,owner,args.run_id,local.machine_state.plan_fingerprint,
              remote,now);
        } else {
          // A dataset claim may outlive the CPU stage. Restore only its
          // immutable owner-bound identity; never re-upload on status.
          const datasetClaim = await env.DB.prepare(`SELECT state FROM owner_provider_operation_claims
            WHERE plan_id=? AND owner_id=? AND fingerprint=? AND operation='kaggle_dataset_create'`)
            .bind(args.run_id, owner, local.machine_state.plan_fingerprint).first();
          if (kernel && datasetClaim?.state !== 'completed') throw new Error('OWNER_PROVIDER_BINDING_INVALID');
          // A claimed-but-unsent operation has not created a provider
          // resource. Re-read the stopped stage and its sender readiness;
          // dispatch will atomically recheck current budget before resuming.
          if (datasetClaim && (datasetClaim.state !== 'claimed' || !ownerKaggleAdmissionConfigured(env))) {
            datasetObservation = true;
            const dataset = await restoreOwnerProviderOperation(env.DB, owner, args.run_id,
              local.machine_state.plan_fingerprint, 'kaggle_dataset_create', now);
            if (!dataset) throw new Error('OWNER_PROVIDER_BINDING_INVALID');
            if (dataset.state === 'preflight_blocked') return { ...local, status:'blocked',
              human_summary:'dataset送信用Sandboxは作成されませんでした。先行資源と予算の状態は未確認です。',
              machine_state:{...local.machine_state,cleanup_state:'unknown'},next_allowed_actions:['training_status'],
              blocking_reason:'SENDER_NOT_CREATED' };
            if (dataset.descriptor.resource !== `${approvedPlan.kaggle_owner}/gc-source-${args.run_id}`)
              throw new Error('OWNER_PROVIDER_BINDING_INVALID');
            let reconciled = null;
            if (dataset.state === 'sending') {
              await reserveOwnerKaggleStatus(env.DB, now);
              if (Number.isSafeInteger(approvedPlan.dataset_verification_runtime_seconds)) {
                if (name === 'training_status') {
                  const current=ownerTrainingExecutionConfig(env);
                  const allowStart = local.machine_state.cancel_requested_at === null &&
                    env.OWNER_KAGGLE_VERIFY_SENDER_ENABLED === 'true' && ownerKaggleAdmissionConfigured(env) &&
                    current.staging_hourly_microusd===approvedPlan.staging_hourly_microusd &&
                    current.quote_expires_at===approvedPlan.quote_expires_at && current.quote_expires_at>now;
                  reconciled = await progressKaggleDatasetVerification(env.DB,dataset.identity,dataset.descriptor,
                    (ticket) => delegate(env,owner,'training_submit',{run_id:args.run_id,
                      plan_fingerprint:local.machine_state.plan_fingerprint,approved_plan:approvedPlan,kaggle_verify_ticket:ticket}),
                    (receipt) => delegate(env,owner,'training_status',{run_id:args.run_id,
                      plan_fingerprint:local.machine_state.plan_fingerprint,approved_plan:approvedPlan,kaggle_verify_receipt:receipt}),
                    {allowStart});
                }
              } else {
                const receipt = { owner, run_id: args.run_id, fingerprint: local.machine_state.plan_fingerprint,
                commit: approvedPlan.commit, account: approvedPlan.kaggle_owner,
                dataset_id: dataset.descriptor.resource, source_sha256: dataset.descriptor.source_sha256,
                wheelhouse_sha256: dataset.descriptor.wheelhouse_sha256 };
                reconciled = await reconcileOwnerProviderOperation(env.DB, dataset.identity, dataset.descriptor,
                () => delegate(env, owner, 'training_status', { run_id: args.run_id,
                  plan_fingerprint: local.machine_state.plan_fingerprint, approved_plan: approvedPlan,
                  kaggle_dataset_receipt: receipt }));
              }
            }
            const verifiedDatasetVersion = dataset.state === 'completed' ? dataset.provider_version
              : reconciled?.state === 'completed' ? reconciled.version : null;
            if (Number.isSafeInteger(verifiedDatasetVersion) && verifiedDatasetVersion > 1) {
              // The one-shot sender accepts only the new private Dataset's v1.
              // Preserve the resource and reservation; neither cleanup nor a
              // safe replacement is established by this observation.
              // Persist the ambiguous state for list/reconnect, but do not
              // overwrite evidence that a run was already observed running.
              const preserveRunning = local.machine_state.state === 'running';
              if (!preserveRunning && !await persistTrainingProviderObservation(env.DB, owner,
                  args.run_id, local.machine_state.plan_fingerprint,
                  {state:'uncertain', observed_at:now}, {requireNoKaggleKernelOnly:true,requireNotRunning:true})) {
                return { ...local, human_summary:'Datasetの状態を保存できず、資源の状態は未確定です。',
                  machine_state:{...local.machine_state,cleanup_state:'unknown'},
                  next_allowed_actions:['training_status'],blocking_reason:'SUBMISSION_OUTCOME_UNCONFIRMED' };
              }
              return { ...local, status:'blocked',
                human_summary:'Datasetの版が想定した1と一致しないため、この経路からGPU実験を投入しません。既存資源とcleanupの状態を確認する必要があります。',
                machine_state:{...local.machine_state,state:preserveRunning ? 'running' : 'uncertain',phase:'dataset_version_conflict',
                  verified_dataset_version:verifiedDatasetVersion,cleanup_state:'unknown',
                  automatic_retry_recommended:false},
                next_allowed_actions:['training_status'],blocking_reason:'KAGGLE_DATASET_VERSION_CONFLICT' };
            }
            remote = (dataset.state === 'completed' && Number.isSafeInteger(dataset.provider_version) && dataset.provider_version > 0 || reconciled?.state === 'completed')
              ? { state: local.machine_state.state === 'uncertain' ? 'uncertain' : 'staging', phase: 'dataset_ready' }
              : { state: 'uncertain', phase: reconciled?.phase === 'verification_stopped_unverified'
                  ? 'dataset_verification_stopped_unverified' : 'dataset_unconfirmed' };
            // A verified dataset advances only while admission remains enabled
            // and the authenticated adapter advertises its configured sender.
            if (dataset.state === 'completed' && dataset.provider_version === 1 &&
                ownerKaggleAdmissionConfigured(env)) {
              const current=ownerTrainingExecutionConfig(env);
              if (current.staging_hourly_microusd!==approvedPlan.staging_hourly_microusd ||
                  current.quote_expires_at!==approvedPlan.quote_expires_at || current.quote_expires_at<=now)
                throw new Error('OWNER_KAGGLE_QUOTE_STALE');
              await reserveOwnerKaggleStatus(env.DB, now);
              const readiness = await delegate(env, owner, 'training_status', { run_id: args.run_id,
                plan_fingerprint: local.machine_state.plan_fingerprint, approved_plan: approvedPlan,
                kaggle_kernel_readiness: {} });
              if (readiness?.ready === true) {
                const row = await env.DB.prepare(`SELECT binding_json,dataset_binding_sha256 FROM owner_kaggle_stage_receipts
                  WHERE plan_id=? AND owner_id=? AND fingerprint=?`).bind(args.run_id, owner, local.machine_state.plan_fingerprint).first();
                if (!row || typeof row.binding_json !== 'string' || row.binding_json.length > 8192 ||
                    row.dataset_binding_sha256 !== dataset.identity.bindingSha256) throw new Error('OWNER_PROVIDER_BINDING_INVALID');
                let binding; try { binding = JSON.parse(row.binding_json); } catch { throw new Error('OWNER_PROVIDER_BINDING_INVALID'); }
                if (!binding || binding.dataset_id !== dataset.descriptor.resource ||
                    binding.kernel_id !== `${approvedPlan.kaggle_owner}/gc-run-${args.run_id}` ||
                    binding.commit !== approvedPlan.commit || !/^[a-f0-9]{64}$/.test(binding.runner_sha256 || ''))
                  throw new Error('OWNER_PROVIDER_BINDING_INVALID');
                const descriptor = { resource: binding.kernel_id, dataset_id: binding.dataset_id,
                  dataset_version: dataset.provider_version, runner_sha256: binding.runner_sha256 };
                const identity = { owner, runId: args.run_id, fingerprint: local.machine_state.plan_fingerprint,
                  operation: 'kaggle_kernel_push', datasetId: binding.dataset_id, datasetVersion: dataset.provider_version, now };
                identity.bindingSha256 = await ownerProviderBindingDigest(identity, descriptor);
                const result = await dispatchOwnerProviderOperation(env.DB, identity, descriptor, async () => {
                  const issuedAt = Math.floor(Date.now() / 1000);
                  if (!await recordOwnerKaggleSandboxIntent(env.DB, identity)) throw new Error('SANDBOX_INTENT_UNAVAILABLE');
                  const sent = await delegate(env, owner, 'training_submit', { run_id: args.run_id, plan_fingerprint: identity.fingerprint,
                    approved_plan: approvedPlan, kaggle_kernel_send_ticket: { owner, run_id: args.run_id,
                      fingerprint: identity.fingerprint, binding_sha256: identity.bindingSha256,
                      dataset_id: descriptor.dataset_id, dataset_version: descriptor.dataset_version,
                      kernel_id: descriptor.resource, runner_sha256: descriptor.runner_sha256,
                      issued_at: issuedAt, expires_at: issuedAt + 30 } });
                  if (sent?.sandbox_id) await recordOwnerKaggleSandboxObservation(env.DB, identity, sent.sandbox_id, false, issuedAt);
                  return sent;
                }, {freshBudget:true});
                if (result.reason === 'SENDER_NOT_CREATED') return { ...local, status:'blocked',
                  human_summary:'kernel送信用Sandboxは作成されませんでした。先行資源と予算の状態は未確認です。',
                  machine_state:{...local.machine_state,cleanup_state:'unknown',
                    control_sandbox:{operation:identity.operation,state:'not_created'}},
                  next_allowed_actions:['training_status'],blocking_reason:'SENDER_NOT_CREATED' };
                remote = { state: 'uncertain', phase: result.state === 'completed' ? 'kernel_submitted' : 'kernel_unconfirmed' };
              }
            }
          } else {
            await reserveOwnerKaggleStatus(env.DB, now);
            stageObservation = true;
            remote = await delegate(env, owner, 'training_status', { run_id: args.run_id,
              plan_fingerprint: local.machine_state.plan_fingerprint, approved_plan: approvedPlan });
            if (remote?.state === 'blocked' && ['OWNER_KAGGLE_STAGE_IMAGE_MISMATCH', 'OWNER_KAGGLE_PIPELINE_NOT_READY'].includes(remote.reason) &&
                Object.keys(remote).sort().join(',') === 'reason,state' &&
                await recordOwnerKaggleStageRejection(env.DB, owner, args.run_id,
                  local.machine_state.plan_fingerprint, remote.reason)) {
              return trainingPlanState(env, owner, args.run_id, false, isConfigured);
            }
            if (!remote || Object.keys(remote).some((key) => !['state', 'phase', 'stage_binding', 'dataset_upload_ready', 'stage_stop'].includes(key)) ||
                !(remote.state === 'staging' && (remote.phase === undefined || remote.phase === 'source_ready') ||
                  remote.state === 'uncertain' && (remote.phase === undefined || remote.phase === 'source_failed'))) {
              throw new Error('PROVIDER_RESULT_INVALID');
            }
            if (remote.phase === 'source_ready') {
              const binding = remote.stage_binding;
              const uploadReady = remote.dataset_upload_ready === true;
              let stageReceipt;
              if (datasetClaim) {
                // Existing receipt and exact unsent claim must match the
                // freshly observed stage; never overwrite either on recovery.
                const saved=await restoreOwnerProviderOperation(env.DB,owner,args.run_id,
                  local.machine_state.plan_fingerprint,'kaggle_dataset_create',now);
                const row=await env.DB.prepare(`SELECT r.binding_json,r.dataset_binding_sha256 FROM owner_kaggle_stage_receipts r
                  JOIN owner_provider_operation_claims c ON c.plan_id=r.plan_id AND c.owner_id=r.owner_id AND c.fingerprint=r.fingerprint
                  WHERE r.plan_id=? AND r.owner_id=? AND r.fingerprint=? AND c.operation='kaggle_dataset_create'
                    AND c.state='claimed' AND NOT EXISTS (SELECT 1 FROM owner_provider_operation_claims k
                      WHERE k.plan_id=r.plan_id AND k.operation='kaggle_kernel_push')`)
                  .bind(args.run_id,owner,local.machine_state.plan_fingerprint).first();
                if (!saved || saved.state!=='claimed' || !row || row.binding_json!==canonicalJson(binding) ||
                    row.dataset_binding_sha256!==saved.identity.bindingSha256 ||
                    saved.descriptor.resource!==binding.dataset_id || saved.descriptor.source_sha256!==binding.source_sha256 ||
                    saved.descriptor.wheelhouse_sha256!==binding.wheelhouse_sha256) throw new Error('OWNER_PROVIDER_BINDING_INVALID');
                stageReceipt={dataset_binding_sha256:row.dataset_binding_sha256};
              } else stageReceipt = await recordOwnerKaggleStageReceipt(env.DB, owner, args.run_id, local.machine_state.plan_fingerprint,
                approvedPlan, binding, now);
              if (remote.stage_stop !== undefined) await recordOwnerKaggleStageStop(env.DB,owner,args.run_id,
                local.machine_state.plan_fingerprint,approvedPlan,remote.stage_stop,now);
              remote = { state: remote.state, phase: remote.phase };
              // Continue only while all local admission flags remain enabled
              // and the signed adapter reports its sender configuration.
              if (ownerKaggleAdmissionConfigured(env) &&
                  uploadReady) {
                const current=ownerTrainingExecutionConfig(env);
                if (current.staging_hourly_microusd!==approvedPlan.staging_hourly_microusd ||
                    current.quote_expires_at!==approvedPlan.quote_expires_at || current.quote_expires_at<=now)
                  throw new Error('OWNER_KAGGLE_QUOTE_STALE');
                {
                  const identity = { owner, runId: args.run_id, fingerprint: local.machine_state.plan_fingerprint,
                    operation: 'kaggle_dataset_create', datasetId: binding.dataset_id, datasetVersion: null,
                    bindingSha256: stageReceipt.dataset_binding_sha256, now };
                  const descriptor = { resource: binding.dataset_id, source_sha256: binding.source_sha256,
                    wheelhouse_sha256: binding.wheelhouse_sha256 };
                  const result = await dispatchOwnerProviderOperation(env.DB, identity, descriptor, async () => {
                    const issuedAt = Math.floor(Date.now() / 1000);
                    if (!await recordOwnerKaggleSandboxIntent(env.DB, identity)) throw new Error('SANDBOX_INTENT_UNAVAILABLE');
                    const sent = await delegate(env, owner, 'training_submit', { run_id: args.run_id,
                      plan_fingerprint: identity.fingerprint, approved_plan: approvedPlan,
                      kaggle_dataset_send_ticket: { owner, run_id: args.run_id, fingerprint: identity.fingerprint,
                        binding_sha256: identity.bindingSha256, dataset_id: descriptor.resource,
                        source_sha256: descriptor.source_sha256, wheelhouse_sha256: descriptor.wheelhouse_sha256,
                        issued_at: issuedAt, expires_at: issuedAt + 30 } });
                    if (sent?.sandbox_id) await recordOwnerKaggleSandboxObservation(env.DB, identity, sent.sandbox_id, false, issuedAt);
                    return sent;
                  }, {freshBudget:true});
                  if (result.reason === 'SENDER_NOT_CREATED') return { ...local, status:'blocked',
                    human_summary:'dataset送信用Sandboxは作成されませんでした。先行資源と予算の状態は未確認です。',
                    machine_state:{...local.machine_state,cleanup_state:'unknown',
                      control_sandbox:{operation:identity.operation,state:'not_created'}},
                    next_allowed_actions:['training_status'],blocking_reason:'SENDER_NOT_CREATED' };
                  // A missing worker, ambiguous response or rejection never
                  // triggers a second send; status must use read-only recovery.
                  remote = { state: result.state === 'completed' ? 'staging' : 'uncertain',
                    phase: result.state === 'completed' ? 'dataset_ready' : 'dataset_unconfirmed' };
                  datasetObservation = true; stageObservation = false;
                }
              }
            } else if (remote.stage_binding !== undefined || remote.stage_stop !== undefined) throw new Error('PROVIDER_RESULT_INVALID');
          }
        }
      } catch (error) {
        if (error?.message === 'KAGGLE_KERNEL_READ_FORBIDDEN') {
          const diagnostic=await readKernelSenderDiagnostic(env.DB,owner,args.run_id,
            local.machine_state.plan_fingerprint).catch(()=>null);
          return kaggleReadDenied(local, approvedPlan.kaggle_owner, args.run_id,diagnostic);
        }
        if (error?.message === 'OWNER_KAGGLE_QUOTE_STALE') return { ...local, status:'blocked',
          human_summary:'保存済みの費用見積もりが期限切れか現在の設定と異なるため、送信を再開しませんでした。',
          machine_state:{...local.machine_state,cleanup_state:'unknown'},next_allowed_actions:['training_status'],
          blocking_reason:'OWNER_KAGGLE_QUOTE_STALE' };
        if (['PROVIDER_STATUS_BUDGET_UNAVAILABLE', 'PROVIDER_STATUS_RATE_LIMITED'].includes(error?.message)) {
          return { ...local, human_summary: '保存済みの状態です。制御処理の呼び出し上限または間隔制限により、今回の照会は行っていません。',
            machine_state: { ...local.machine_state, provider_sync_skipped: error.message },
            next_allowed_actions: ['training_status'], blocking_reason: null };
        }
        if (!kagglePhaseDetermined) return { ...local,
          human_summary: '保存済みの状態です。投入段階を確認できず、今回は更新していません。',
          machine_state: { ...local.machine_state, cleanup_state: 'unknown' },
          next_allowed_actions: ['training_status'], blocking_reason: 'SUBMISSION_OUTCOME_UNCONFIRMED' };
        if (kaggleOutputAttempted) return { ...local,
          human_summary: 'Kaggleの終了は確認しましたが、結果を取得できません。現在の結果読取は合計64 MiB・読取12秒が上限です。同じrunを再確認できます。',
          machine_state: { ...local.machine_state, cleanup_state:'unknown' },
          next_allowed_actions:['training_status'], blocking_reason:'PROVIDER_RESULT_UNAVAILABLE' };
        remote = { state: 'uncertain' };
      }
    } else {
      remote = await delegate(env, owner, delegateName, {
        run_id: args.run_id, plan_fingerprint: local.machine_state.plan_fingerprint, approved_plan: approvedPlan,
      });
    }
    const adapterOutcomeUnknown = remote?.state === "not_found" || remote?.state === "uncertain";
    const knownTerminal = ["succeeded", "completed_gpu_unverified", "failed", "cancelled"].includes(local.machine_state.state);
    // An unavailable adapter is not a new provider result. Preserve the
    // durable Kaggle output while continuing to report cleanup as unknown.
    if ((adapterOutcomeUnknown || ["staging", "running", "cleanup_pending"].includes(remote?.state)) &&
        local.machine_state.state === "completed_gpu_unverified") {
      return { ...local, human_summary: "処理は終了しましたがGPU使用とcleanupは確認できていません。同じrunを照合します。",
        machine_state: { ...local.machine_state, cleanup_state: "unknown" },
        next_allowed_actions: ["training_status"],
        blocking_reason: adapterOutcomeUnknown ? "SUBMISSION_OUTCOME_UNCONFIRMED" : null };
    }
    if ((adapterOutcomeUnknown || ["staging", "running", "cleanup_pending"].includes(remote?.state)) &&
        local.machine_state.state === "failed" && approvedPlan.provider === 'kaggle' &&
        approvedPlan.execution_kind === 'owner_selected_python') {
      return { ...local, human_summary: '実験は失敗しました。cleanupの確認を続けます。',
        machine_state: { ...local.machine_state, cleanup_state:'unknown' },
        next_allowed_actions:['training_status'],
        blocking_reason: adapterOutcomeUnknown ? 'SUBMISSION_OUTCOME_UNCONFIRMED' : null };
    }
    let state = adapterOutcomeUnknown ? (knownTerminal ? local.machine_state.state
      : local.machine_state.cancel_requested_at !== null && approvedPlan.provider !== 'kaggle'
        ? "cancel_requested" : "uncertain") : remote?.state;
    if (local.machine_state.cancel_requested_at !== null && approvedPlan.provider !== 'kaggle' &&
        ["staging", "running", "uncertain"].includes(state)) state = "cancel_requested";
    if (!["staging", "running", "cleanup_pending", "cancel_requested", "cancelled", "succeeded", "completed_gpu_unverified", "failed", "uncertain"].includes(state) ||
        (state === "completed_gpu_unverified" &&
          (approvedPlan.provider !== "kaggle" || approvedPlan.execution_kind !== "owner_selected_python" ||
           remote?.gpu_used !== null || remote?.gpu != null))) {
      throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
    }
    const observedAt = Math.floor(Date.now() / 1000);
    // The terminal result is the durable authority for an output read. Keep
    // the previous cleanup_pending observation until that result is saved;
    // otherwise a failed result write can strand the run in a terminal state.
    const cachedPartial = approvedPlan.provider === 'kaggle' && state === 'cleanup_pending' &&
      remote?.provider_state === 'complete' && local.machine_state.partial_result_reason === 'CHECKPOINT_EXCEEDS_READ_LIMIT' &&
      /^[a-f0-9]{64}$/.test(local.machine_state.checkpoint_reported_sha256 || '');
    const partialKaggleOutput = state === 'cleanup_pending' &&
      (kaggleOutputAttempted && remote?.partial_result_reason === 'CHECKPOINT_EXCEEDS_READ_LIMIT' || cachedPartial);
    const partial = cachedPartial ? local.machine_state : remote;
    const phase = kaggleStatusRead && approvedPlan.provider==='kaggle'
      ? kagglePhase(state,remote?.provider_state) : null;
    if ((!kaggleOutputAttempted || partialKaggleOutput) && !await persistTrainingProviderObservation(env.DB, owner, args.run_id,
      local.machine_state.plan_fingerprint, { state, observed_at: observedAt, ...(phase ? {kaggle_phase:phase}:{}), ...(partialKaggleOutput ? {
        ...(partial.kaggle_process_sm_observed === true ? {kaggle_process_sm_observed:true} : {}),
        partial_result_reason:partial.partial_result_reason, checkpoint_state:partial.checkpoint_state,
        checkpoint_reported_size_bytes:partial.checkpoint_reported_size_bytes,
        checkpoint_reported_sha256:partial.checkpoint_reported_sha256, metrics:partial.metrics } : {}) },
      { requireNoKaggleKernelClaim: stageObservation, requireNoKaggleKernelOnly: datasetObservation,
        allowReplacePartial: local.machine_state.partial_result_reason === 'CHECKPOINT_EXCEEDS_READ_LIMIT' })) {
      if (stageObservation || datasetObservation) {
        // The kernel may have been claimed while the stage RPC was in flight.
        // Return durable state and let the next status reconcile that claim.
        const saved = await trainingPlanState(env, owner, args.run_id, false, isConfigured);
        return { ...saved, ...(datasetObservation && ['kernel_submitted','kernel_unconfirmed'].includes(remote?.phase)
          ? { human_summary:'Datasetの照合後、同じrunのKaggle投入状態を確認しています。cleanupは未確認です。',
              machine_state:{...saved.machine_state,phase:remote.phase,cleanup_state:'unknown'} } : {}),
          next_allowed_actions: ['training_status'] };
      }
      throw new Error("TRAINING_OBSERVATION_PERSIST_FAILED");
    }
    if (state === "cancel_requested" && local.machine_state.cancel_requested_at !== null &&
        remote?.cancelled_stage_attestation) {
      try {
        await recordCancelledStageAdmission(env, owner, args.run_id, local.machine_state.plan_fingerprint,
          remote.cancelled_stage_attestation, observedAt);
      } catch { console.error("cancelled_stage_admission_observation_not_saved"); }
    }
    const nextActions = ["staging", "running"].includes(state) ?
      (approvedPlan.provider === 'kaggle' ? ["training_status"] : ["training_status", "training_cancel"])
      : state === "cleanup_pending" ? ["training_status"]
      : ["cancel_requested", "uncertain"].includes(state) ? ["training_status"]
      : (["succeeded", "completed_gpu_unverified"].includes(state) || (local.machine_state.execution_kind === "owner_selected_python"
        ? RECOVERABLE_CHECKPOINT_FAILURES.has(remote.failure_code)
        : remote.failure_code === "TRAINING_RUNTIME_LIMIT")) &&
        !(approvedPlan.provider === 'kaggle' && approvedPlan.manifest?.task === 'evaluate' && !remote.checkpoint)
        ? ["training_checkpoint"] : [];
    if (partialKaggleOutput && env.OWNER_KAGGLE_PARTIAL_CHECKPOINT_READ_ENABLED === 'true' &&
        env.OWNER_KAGGLE_OUTPUT_READ_ENABLED === 'true') nextActions.push('training_checkpoint');
    if (partialKaggleOutput && env.OWNER_KAGGLE_EXPORT_RELEASE_ENABLED === 'true' &&
        partial?.checkpoint_state === 'unverified' && /^[a-f0-9]{64}$/.test(partial?.checkpoint_reported_sha256 || '') &&
        Number.isSafeInteger(partial?.checkpoint_reported_size_bytes) && partial.checkpoint_reported_size_bytes > 0 &&
        partial.checkpoint_reported_size_bytes <= 1024**3)
      nextActions.push('training_checkpoint_export');
    if (["succeeded", "completed_gpu_unverified"].includes(state) && Array.isArray(remote.artifacts) && remote.artifacts.length > 0) {
      nextActions.push("training_artifact");
    }
    let cleanupConfirmed = ["succeeded", "completed_gpu_unverified", "failed", "cancelled"].includes(state) &&
      (remote?.cleanup_state === "confirmed" || remote?.cleanup === "confirmed");
    if (remote?.legacy_cleanup_evidence) {
      cleanupConfirmed = cleanupConfirmed && knownTerminal && local.machine_state.state === state &&
        await recordLegacyCleanupEvidence(env.DB, owner, args.run_id, local.machine_state.plan_fingerprint,
          remote.legacy_cleanup_evidence, observedAt);
    }
    if (state === "completed_gpu_unverified" && !cleanupConfirmed) {
      if (approvedPlan.provider === 'kaggle' && env.OWNER_KAGGLE_OUTPUT_READ_ENABLED === 'true')
        nextActions.push('training_status');
      else nextActions.splice(0, nextActions.length, "training_status");
    } else if (["succeeded", "failed", "cancelled"].includes(state) && !cleanupConfirmed) nextActions.push("training_status");
    const persistedResult = ["succeeded", "completed_gpu_unverified", "failed", "cancelled"].includes(state) ? { ...remote,
      execution_kind: local.machine_state.execution_kind || "map_training",
      cleanup: cleanupConfirmed ? "confirmed" : "unknown" } : null;
    if (persistedResult && !await persistTrainingTerminalResult(env.DB, owner, args.run_id,
      local.machine_state.plan_fingerprint, persistedResult, observedAt) &&
        (cleanupConfirmed || state === "completed_gpu_unverified" || kaggleOutputAttempted)) {
      throw new Error("TRAINING_CLEANUP_PERSIST_FAILED");
    }
    if (kaggleOutputAttempted && state==='completed_gpu_unverified' &&
        env.OWNER_KAGGLE_STOPPED_FENCE_ENABLED==='true') {
      const saved=await trainingPlanState(env,owner,args.run_id,false,isConfigured);
      if (saved.machine_state.result_source==='saved_kaggle_output') return saved;
    }
    const { legacy_cleanup_evidence: _internalEvidence, cancelled_stage_attestation: _stageAttestation,
      cleanup_state: _remoteCleanup,
      cleanup: _remoteCleanupAlias, ...publicRemote } = remote;
    const preparation = approvedPlan.provider === 'kaggle' && approvedPlan.execution_kind === 'owner_selected_python'
      ? kagglePreparationSummary(remote?.phase,adapterOutcomeUnknown) : null;
    return { ...local, human_summary: preparation || (adapterOutcomeUnknown
        ? "Modalの実行結果を確定できないため、provider resource・cleanup状態は不明です。二重実行を避けて同じrunの照合を続けます。"
        : partialKaggleOutput
        ? "metricsは取得しました。checkpointは大きいため未検証で、GPU使用とcleanupも未確認です。"
        : state === "completed_gpu_unverified"
        ? "処理は終了しましたが、実GPUの使用は確認できていません。"
        : kaggleSummary(phase) || "学習実行状態です。"),
      machine_state: { ...local.machine_state, ...publicRemote, state, observed_at: observedAt,
        ...(phase ? kaggleProgress({state,kaggle_phase:phase}) : {}),
        ...(approvedPlan.provider === 'kaggle' && approvedPlan.execution_kind === 'owner_selected_python'
          ? { provider_dataset_version: 'unverified', input_integrity: 'runner_checks_before_execution_not_independently_verified' } : {}),
        ...(state === "completed_gpu_unverified" ? { gpu_used: null, gpu_usage_evidence: "unverified" } : {}),
        ...(adapterOutcomeUnknown ? { provider_resource_created: "unknown", cleanup_state: "unknown" } : {}),
        ...(cleanupConfirmed ? { cleanup_state: "confirmed" } : {}) },
      next_allowed_actions: nextActions,
      ...(adapterOutcomeUnknown ? { blocking_reason: "SUBMISSION_OUTCOME_UNCONFIRMED" } : {}) };
  }
  if (name === "training_submit") return submitTrainingPlan(env, owner, args, delegate,
    isConfigured, getSourceToken);
  if (name === "training_prepare") return prepareTrainingPlan(env, owner, args, getSourceToken, isConfigured);
  if (name === "training_preview") {
    const preview = await previewTrainingPlan(env, owner, args, getSourceToken);
    if (args.provider==='runpod_gpu') return presentRunpodPreview(env,preview);
    const candidate = preview.machine_state?.candidate_plan;
    if (args.provider === 'huggingface_space' && candidate?.task === 'evaluate' &&
        candidate.paid_fallback_allowed === false && candidate.requested_gpu_cost_ceiling_microusd === 0 &&
        env.OWNER_HF_QUOTA_PREFLIGHT_ENABLED === 'true') {
      const observation = await observeOwnerHfQuota(env,owner,candidate.runtime_seconds,delegate,isConfigured);
      preview.machine_state.owner_hf_readiness = observation;
      if (observation.observation_reason==='HF_LOCAL_OBSERVATION_LIMIT') {
        const retry=new Date(observation.retry_at_unix_seconds*1000).toISOString();
        preview.human_summary += ' GPU Control側の照会制限により、Hugging Faceへの問い合わせは行っていません。無料枠とSpaceの次回照会は '+retry+' 以降です。';
        return preview;
      }
      if (observation.space_access === 'verified' && observation.zero_gpu_configured === true) {
        preview.machine_state.expected_space_revision = observation.space_revision;
      }
      preview.human_summary += ({sufficient:' 照会時点の無料枠は指定時間分あります。', insufficient:' 無料枠が不足しています。',
        unsafe:' 無料枠の超過利用が報告されています。', unknown:' 無料枠は未確認です。'})[observation.quota_state];
      preview.human_summary += observation.space_access === 'verified'
        ? ' 非公開Spaceの読み取り確認済み（'+observation.space_stage+'）。GPU確保・実行はしていません。'
        : ' 非公開Spaceの状態は未確認です。';
      if (observation.receipt_channel==='receiver_verified')
        preview.human_summary += ' 固定版の評価受付と結果照会を確認しました。実行承認と費用確認は別途必要です。';
      else if (observation.receipt_channel==='verified_empty_lookup')
        preview.human_summary += ' 結果照会の署名付き疎通を確認しました。';
      else if (observation.receipt_channel && observation.receipt_channel!=='not_checked')
        preview.human_summary += ' 結果照会経路の確認に失敗しました（'+observation.receipt_channel+'）。';
    }
    return preview;
  }
  if (name === "training_list") return listTrainingSources(env.DB, owner, env);
  if (name === "training_inspect") return inspectTrainingSource(env, owner, args.registration_id,
    getSourceToken, ownerTrainingExecutionConfig(env));
  if (name === "training_register") {
    const repository = parseTrainingRepository(args.repository);
    const configuredMapSha = mapTrainingConfiguration(env).source_sha;
    const selectedProvider = ["kaggle", "huggingface_space", "runpod_gpu"].includes(args.provider);
    const existingSelectedSource = async (result) => {
      if (!selectedProvider || result.blocking_reason !== "TRAINING_REGISTRATION_LANE_CONFLICT") return result;
      const source = await findOwnedTrainingSource(env.DB, owner, { repository, commit: result.machine_state.commit });
      return { schema_version: 2, status: "ok",
        human_summary: "既存の固定コミット登録を使用します。選択したプロバイダーで実験契約を確認してください。",
        machine_state: { ...source, state: "registered" }, next_allowed_actions: ["training_prepare","training_preview"], blocking_reason: null };
    };
    if (args.branch !== undefined) {
      const token = await getSourceToken(repository);
      const selected = await resolvePublicDefaultBranchCommit(repository, fetch, token, args.branch);
      const result = await registerTrainingSource(env.DB, owner, {...args,commit:selected.commit},
        {executionKind:'owner_selected_python'});
      const selectedResult = await existingSelectedSource(result);
      return {...selectedResult, machine_state:{...selectedResult.machine_state,source_branch:args.branch}};
    }
    const isMap = !selectedProvider && repository === MAP_TRAINING_REPOSITORY &&
      /^[0-9a-f]{40}$/.test(configuredMapSha || "") && args.commit === configuredMapSha;
    let installationToken = null;
    if (!isMap && (args.dataset !== undefined || args.run_name !== undefined || args.steps !== undefined)) {
      return registerTrainingSource(env.DB, owner, args, { executionKind: "owner_selected_python" });
    }
    if (!isMap) installationToken = await getSourceToken(repository);
    if (!isMap && args.commit !== undefined) {
      await verifyGithubCommit(repository, args.commit, fetch, installationToken);
    }
    const resolver = (slug) => resolvePublicDefaultBranchCommit(slug, fetch, installationToken);
    const result = await registerTrainingSource(env.DB, owner, args, { resolveCommit: resolver,
      executionKind: isMap ? "map_training" : "owner_selected_python" });
    return existingSelectedSource(result);
  }
  throw new Error("TRAINING_TOOL_NOT_SUPPORTED");
}

// A private or absent notebook can both return 403. Never use a provider-supplied URL.
function describeSender(stage) {
  return ({
          validate:'送信用の入力検査で停止しました。',
          identity:'Kaggleのアカウントまたは権限の確認中に停止しました。',
          list:'既存Notebookの照合中に停止しました。',
          construct:'Notebookの送信データ作成中に停止しました。',
          sending:'Kaggleへの保存要求が受理されたか不明です。',
          dataset_rejected:'Kaggleが入力Datasetを拒否しました。',
          metadata_rejected:'KaggleがNotebook設定を拒否しました。',
          provider_error:'Kaggleが保存時にエラーを返しました。',
          response_unverified:'Kaggleの保存応答から対象バージョンを確認できません。',
          version_reported:'Kaggleがバージョン1を返しました。実行状態は未確認です。',
        })[stage];
}

export function kaggleReadDenied(local, account, runId, observation=null) {
  const diagnostic=senderDiagnostic(observation);
  const url = typeof account === 'string' && /^[A-Za-z0-9][A-Za-z0-9_-]{0,49}$/.test(account) &&
    typeof runId === 'string' && /^[a-f0-9]{32}$/.test(runId) && runId === local.machine_state.run_id
    ? `https://www.kaggle.com/code/${account}/gc-run-${runId}` : null;
  const datasetUrl = url ? `https://www.kaggle.com/datasets/${account}/gc-source-${runId}/code` : null;
  return { ...local, status:'blocked',
    human_summary:(describeSender(diagnostic?.sender_stage)||'')+'Kaggleが対象Notebookの読み取りを拒否しました（403）。実行の有無と資源解放は未確認です。自動照会と再投入を停止してください。' +
      (url ? `所有者アカウントで ${url} を確認し、開けなければ ${datasetUrl} の「Your Work」を確認してください。0件でも未作成とは判定できません。アクセスを復旧したら、このチャットで「同じ実験の結果を再確認して」と伝えてください。` : ''),
    machine_state:{...local.machine_state, cleanup_state:'unknown', kernel_sender:diagnostic, provider_lookup_url:url,
      provider_dataset_code_url:datasetUrl,
      owner_recovery:url ? {after:'owner_requests_recheck_after_access_restored',
        tool:'training_status', arguments:{run_id:runId}, result_destination:'requesting_chat'} : null,
      automatic_retry_allowed:false, resubmit_allowed:false},
    next_allowed_actions:[], blocking_reason:'KAGGLE_KERNEL_READ_FORBIDDEN' };
}
