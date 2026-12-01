import { readDelegatedPlan as delegatedPlan, persistProviderAdapterObservation,
  publicProviderAdapterResponse } from "./provider_adapter_run_store.js";
import { WORKLOADS } from "./workload_registry.js";
import { GOOGLE_COLAB_WORKLOAD, decodeLegacyGoogleColabResult } from "./retired_colab_history.js";
import { readRetiredColabArtifact } from "./retired_colab_artifacts.js";
import { RETIRED_COLAB_PROVIDER_ID } from "./retired_provider_policy.js";
import { callProviderAdapterTool, deriveZeroGpuCompletionCapability } from "./provider_adapter_client.js";
import { PROVIDER_ARTIFACT_ID, providerArtifactPath } from "./provider_artifact_contract.js";
import { markModalGpuLeaseCancelPending, releaseCleanModalGpuLease } from "./modal_gpu_active_lease.js";
import { PUBLIC_CLEANUP_STATES, PUBLIC_RUN_STATES } from "./provider_lifecycle_contract.js";
import { runCleanupConfirmedAfterTerminal } from "./run_output_policy.js";

const KAGGLE_WORKLOAD = WORKLOADS.kaggle_training.id;
const MODAL_GPU_WORKLOAD = WORKLOADS.modal_gpu_canary.id;
function persistedCleanupState(response) {
  const value = response?.machine_state?.cleanup_state || response?.machine_state?.result?.cleanup_state ||
    response?.result?.cleanup_state || (response?.cleanup_confirmed === true ? "confirmed" : "unknown");
  return PUBLIC_CLEANUP_STATES.includes(value) ? value : "unknown";
}

function cleanupBlockedResponse(runId, response) {
  const observedState = response?.machine_state?.state;
  const state = PUBLIC_RUN_STATES.includes(observedState) ? observedState : "unknown";
  const cleanup = persistedCleanupState(response);
  return { schema_version: 2, status: "blocked",
    human_summary: "providerの終端状態とcleanupが確認されるまで、確定結果とartifactは取得できません。",
    machine_state: { run_id: runId, state, cleanup_state: cleanup, result_available: false },
    next_allowed_actions: ["experiment_status"],
    blocking_reason: cleanup === "confirmed" ? "RESULT_NOT_READY" : "CLEANUP_UNCONFIRMED" };
}

/** Route status, cancel, and artifact operations for an owner-bound delegated run. */
export async function maybeDelegateRunTool(env, owner, name, args) {
  const plan = await delegatedPlan(env, owner, args.run_id);
  if (!plan) return null;
  // A RunPod run created by the native Sites lifecycle can coexist with a
  // stale gateway_delegated_plans row from the pre-native deployment. Prefer
  // the authoritative native run so status/cancel can reconcile and release
  // its provider-account lease instead of calling the retired adapter path.
  const nativeRunpodRun = await env.DB.prepare(`SELECT r.id FROM runs r
    JOIN plans p ON p.id=r.plan_id
    WHERE r.id=? AND r.owner_id=? AND p.provider='runpod_gpu' LIMIT 1`)
    .bind(args.run_id, owner).first();
  if (nativeRunpodRun) return null;
  if (plan.workload === GOOGLE_COLAB_WORKLOAD) {
    if (name === "experiment_artifact") return readRetiredColabArtifact(env, owner, args);
    return readRetiredColabRun(plan, name);
  }
  if (plan.cancelled_at && plan.state === "prepared") {
    return { schema_version: 2, status: "ok", human_summary: "Prepared provider plan was cancelled before submission; no provider resource was created.",
      machine_state: { run_id: plan.id, state: "cancelled", workload: plan.workload,
        provider_resource_created: false, cleanup_state: "confirmed", cancelled_at: plan.cancelled_at },
      next_allowed_actions: [], blocking_reason: null };
  }
  if (plan.state === "prepared") {
    const now = Math.floor(Date.now() / 1000);
    const expired = plan.expires_at < now;
    const localState = expired ? "expired" : "prepared";
    if (name === "experiment_status") return {
      schema_version: 2,
      status: expired ? "blocked" : "ok",
      human_summary: expired
        ? "Prepared provider plan expired before submission; no provider resource was created."
        : "Prepared provider plan retrieved; no provider resource has been created yet.",
      machine_state: { run_id: plan.id, state: localState, workload: plan.workload,
        plan_fingerprint: plan.fingerprint, expires_at: plan.expires_at,
        provider_resource_created: false, cleanup_state: "not_required" },
      next_allowed_actions: expired ? [] : ["experiment_submit", "experiment_cancel"],
      blocking_reason: expired ? "PLAN_EXPIRED_OR_ALREADY_USED" : null,
    };
    if (name === "experiment_cancel") {
      const cancelled = await env.DB.prepare(`UPDATE gateway_delegated_plans SET cancelled_at=?, updated_at=?
        WHERE owner_id=? AND id=? AND state='prepared' AND cancelled_at IS NULL
        RETURNING id, cancelled_at`).bind(now, now, owner, args.run_id).first();
      if (!cancelled) {
        const latest = await delegatedPlan(env, owner, args.run_id);
        if (latest?.state === "submitted") return maybeDelegateRunTool(env, owner, "experiment_cancel", args);
        if (!latest?.cancelled_at) throw new Error("DELEGATED_PLAN_CANCELLATION_NOT_CONFIRMED");
      }
      return { schema_version: 2, status: "ok",
        human_summary: "Prepared provider plan cancelled before submission; no provider resource was created.",
        machine_state: { run_id: plan.id, state: "cancelled", cancelled_at: cancelled?.cancelled_at || plan.cancelled_at || now, workload: plan.workload,
          provider_resource_created: false, cleanup_state: "confirmed" },
        next_allowed_actions: [], blocking_reason: null };
    }
    return { schema_version: 2, status: "blocked",
      human_summary: "The provider run has not been submitted, so no result or artifact exists.",
      machine_state: { run_id: plan.id, state: localState, workload: plan.workload,
        provider_resource_created: false, cleanup_state: "not_required" },
      next_allowed_actions: expired ? [] : ["experiment_status"],
      blocking_reason: expired ? "PLAN_EXPIRED_OR_ALREADY_USED" : "RESULT_NOT_READY" };
  }
  let providerHandle = plan.provider_handle_json === null || plan.provider_handle_json === undefined
    ? null : JSON.parse(plan.provider_handle_json);
  let approvedPlan;
  try { approvedPlan = JSON.parse(plan.approved_plan_json); } catch { approvedPlan = null; }
  if (!approvedPlan || typeof approvedPlan !== "object" || Array.isArray(approvedPlan)) {
    throw new Error("GATEWAY_DELEGATION_INVALID_PLAN");
  }
  if (!providerHandle && plan.submit_attempted_at) providerHandle = {
    transport: "modal_spawn_v1", run_id: plan.id, plan_fingerprint: plan.fingerprint,
    provider: approvedPlan.provider,
  };
  let externalArtifact = null;
  if (name === "experiment_artifact") {
    let persistedResponse;
    try { persistedResponse = JSON.parse(plan.provider_response_json); } catch { persistedResponse = null; }
    if (!runCleanupConfirmedAfterTerminal({ state: persistedResponse?.machine_state?.state,
      cleanup_state: persistedCleanupState(persistedResponse) })) {
      return cleanupBlockedResponse(args.run_id, persistedResponse);
    }
    const result = persistedResponse?.result || persistedResponse?.machine_state?.result;
    const references = Array.isArray(result?.external_artifacts) ? result.external_artifacts : [];
    externalArtifact = references.find((reference) => reference?.service === "huggingface_hub" &&
      reference?.run_id === args.run_id && reference?.path_in_repo === providerArtifactPath(args.run_id) &&
      (reference?.artifact_id === undefined || reference.artifact_id === args.artifact_id));
    if (!externalArtifact || args.artifact_id !== PROVIDER_ARTIFACT_ID) {
      return { schema_version: 2, status: "blocked",
        human_summary: "This run has no MCP-readable external artifact.",
        machine_state: { run_id: args.run_id, artifact_id: args.artifact_id },
        next_allowed_actions: ["experiment_result"], blocking_reason: "ARTIFACT_NOT_READY" };
    }
  }
  const zeroGpuReceipt = plan.workload === WORKLOADS.huggingface_evaluation.id &&
    typeof plan.zero_gpu_receipt_json === "string"
    ? (() => { try { return JSON.parse(plan.zero_gpu_receipt_json); } catch { return null; } })()
    : null;
  const zeroGpuCompletion = !zeroGpuReceipt &&
    plan.workload === WORKLOADS.huggingface_evaluation.id &&
    ["experiment_status", "experiment_result"].includes(name) &&
    typeof plan.zero_gpu_request_id === "string" &&
    Number.isSafeInteger(plan.zero_gpu_capability_expires_at) &&
    plan.zero_gpu_capability_expires_at >= Math.floor(Date.now() / 1000)
    ? {
        request_id: plan.zero_gpu_request_id,
        capability: await deriveZeroGpuCompletionCapability(env, plan.id, plan.fingerprint,
          plan.zero_gpu_request_id, plan.zero_gpu_capability_expires_at),
        expires_at: plan.zero_gpu_capability_expires_at,
      }
    : null;
  const delegatedArgs = name === "experiment_artifact"
    ? { run_id: args.run_id, artifact_id: args.artifact_id, offset: args.offset,
      length: args.max_bytes, provider_handle: providerHandle, external_artifact: externalArtifact }
    : { ...args, provider_handle: providerHandle,
      ...(zeroGpuReceipt ? { zero_gpu_receipt: zeroGpuReceipt } : {}),
      ...(zeroGpuCompletion ? { zero_gpu_completion: zeroGpuCompletion } : {}),
      ...(plan.workload === KAGGLE_WORKLOAD ? { runtime_seconds: approvedPlan.runtime_seconds } : {}) };
  if (plan.workload === MODAL_GPU_WORKLOAD && name === "experiment_cancel") {
    await markModalGpuLeaseCancelPending(env, {
      runId: args.run_id, fingerprint: plan.fingerprint, now: Math.floor(Date.now() / 1000),
    });
  }
  let response;
  try {
    response = await callProviderAdapterTool(env, owner, name, delegatedArgs);
  } catch (error) {
    if (plan.submit_attempted_at && !plan.provider_handle_json && name !== "experiment_artifact") {
      return { schema_version: 2, status: "pending",
        human_summary: "Submitの応答が未確定です。新しいrunは作らず、同じrunの受付記録を照合しています。",
        machine_state: { run_id: plan.id, state: "uncertain", provider: approvedPlan.provider,
          submission_attempted: true, provider_resource_created: "unknown", cleanup_state: "unknown" },
        next_allowed_actions: ["experiment_status"], blocking_reason: "SUBMISSION_OUTCOME_UNCONFIRMED" };
    }
    throw error;
  }
  // Artifact reads are read-only. Persisting a chunk response would replace
  // the terminal provider result that owns the immutable external reference,
  // break subsequent chunks, and retain private artifact bytes in D1.
  if (name !== "experiment_artifact") {
    response = await persistProviderAdapterObservation(env, owner, args.run_id, response);
  }
  if (name === "experiment_result" &&
      !runCleanupConfirmedAfterTerminal({ state: response?.machine_state?.state,
        cleanup_state: persistedCleanupState(response) })) {
    return cleanupBlockedResponse(args.run_id, response);
  }
  if (plan.workload === MODAL_GPU_WORKLOAD &&
      runCleanupConfirmedAfterTerminal(response?.machine_state || {})) {
    await releaseCleanModalGpuLease(env, { runId: args.run_id, fingerprint: plan.fingerprint });
  }
  return publicProviderAdapterResponse(response);
}

/** Historical Colab runs are served from the owner-scoped D1/R2 ledger only. */
function readRetiredColabRun(plan, name) {
  const now = Math.floor(Date.now() / 1000);
  const state = plan.cancelled_at && plan.state === "prepared" ? "cancelled"
    : plan.state === "prepared" && plan.expires_at <= now ? "expired"
      : plan.state === "prepared" ? "prepared" : plan.provider_state || "uncertain";
  let saved = null;
  try { saved = JSON.parse(plan.provider_response_json); } catch {}
  const savedMachine = saved?.machine_state && typeof saved.machine_state === "object" ? saved.machine_state : {};
  const cleanup = savedMachine.cleanup_state || savedMachine.cleanup || "unknown";
  const result = savedMachine.result || saved?.result || decodeLegacyGoogleColabResult(saved, plan.id);
  const resultAvailable = runCleanupConfirmedAfterTerminal({ state, cleanup_state: cleanup }) && Boolean(result);
  if (name === "experiment_cancel") return { schema_version: 2, status: "blocked",
    human_summary: "この保存済みColab runは廃止済みproviderです。Google側の資源を操作せず、所有者がGoogle Colabで状態を確認してください。",
    machine_state: { run_id: plan.id, state, provider: RETIRED_COLAB_PROVIDER_ID, cleanup_state: cleanup },
    next_allowed_actions: ["experiment_status"], blocking_reason: "PROVIDER_RETIRED" };
  if (name === "experiment_result" && !resultAvailable) return {
    schema_version: 2, status: "blocked", human_summary: "保存済み結果またはcleanup確認がありません。Colabへは接続せず、同じrunの保存記録だけを参照しています。",
    machine_state: { run_id: plan.id, state, provider: RETIRED_COLAB_PROVIDER_ID, cleanup_state: cleanup,
      result_available: false }, next_allowed_actions: ["experiment_status"],
    blocking_reason: cleanup !== "confirmed" ? "CLEANUP_UNCONFIRMED" : "RESULT_NOT_READY" };
  const machine = { run_id: plan.id, state, provider: RETIRED_COLAB_PROVIDER_ID, workload: plan.workload,
    cleanup_state: state === "prepared" || state === "expired" || state === "cancelled" && !plan.submit_attempted_at
      ? "not_required" : cleanup,
    result_available: resultAvailable, ...(name === "experiment_result" && resultAvailable ? { result } : {}) };
  return { schema_version: 2, status: state === "uncertain" ? "pending" : "ok",
    human_summary: "廃止済みColab runの保存済み状態を読み取りました。Google providerへの接続やresource操作は行っていません。",
    machine_state: machine, next_allowed_actions: state === "prepared" ? [] : [],
    blocking_reason: state === "uncertain" ? "PROVIDER_RETIRED_STATE_UNVERIFIABLE" : null };
}
