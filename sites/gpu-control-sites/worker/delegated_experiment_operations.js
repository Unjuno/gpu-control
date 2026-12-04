import { readDelegatedPlan as delegatedPlan, persistProviderAdapterObservation,
  publicProviderAdapterResponse } from "./provider_adapter_run_store.js";
import { WORKLOADS } from "./workload_registry.js";
import { GOOGLE_COLAB_WORKLOAD } from "./google_colab_plan.js";
import { googleColabRunTool } from "./google_colab_lifecycle.js";
import { readGoogleColabArtifact } from "./google_colab_artifacts.js";
import { callProviderAdapterTool } from "./provider_adapter_client.js";
import { PROVIDER_ARTIFACT_ID, providerArtifactPath } from "./provider_artifact_contract.js";
import { markModalGpuLeaseCancelPending, releaseCleanModalGpuLease } from "./modal_gpu_active_lease.js";

const KAGGLE_WORKLOAD = WORKLOADS.kaggle_training.id;
const MODAL_GPU_WORKLOAD = WORKLOADS.modal_gpu_canary.id;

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
    if (name === "experiment_artifact") return readGoogleColabArtifact(env, owner, args);
    return googleColabRunTool(env, owner, name, args.run_id);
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
  const delegatedArgs = name === "experiment_artifact"
    ? { run_id: args.run_id, artifact_id: args.artifact_id, offset: args.offset,
      length: args.max_bytes, provider_handle: providerHandle, external_artifact: externalArtifact }
    : { ...args, provider_handle: providerHandle,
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
    await persistProviderAdapterObservation(env, owner, args.run_id, response);
  }
  if (plan.workload === MODAL_GPU_WORKLOAD &&
      ["succeeded", "failed", "cancelled"].includes(response?.machine_state?.state) &&
      response?.machine_state?.cleanup_state === "confirmed") {
    await releaseCleanModalGpuLease(env, { runId: args.run_id, fingerprint: plan.fingerprint });
  }
  return publicProviderAdapterResponse(response);
}
