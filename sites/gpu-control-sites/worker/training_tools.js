import { prepareTrainingPlan } from "./training_prepare.js";
import { previewTrainingPlan } from "./training_preview.js";
import { submitTrainingPlan } from "./training_submit.js";
import { loadApprovedTrainingPlan, trainingPlanState } from "./training_plan_state.js";
import { persistTrainingObservation, persistTrainingTerminalResult } from "./training_provider_observations.js";
import { ownerTrainingExecutionConfig } from "./training_runtime_profile.js";
import { listTrainingSources, MAP_TRAINING_REPOSITORY, parseTrainingRepository, registerTrainingSource,
  resolvePublicDefaultBranchCommit, verifyGithubCommit } from "./training_source.js";
import { inspectTrainingSource } from "./training_inspection.js";
import { TRAINING_CANCELLABLE_STATES, TRAINING_CLEANUP_ORDER, TRAINING_OBSERVATION_STATES,
  TRAINING_RECONCILIATION_ORDER, TRAINING_RECONCILIATION_STATES, TRAINING_TERMINAL_STATES }
  from "./provider_lifecycle_contract.js";
import { projectTerminalTrainingObservation } from "./training_run_projection.js";

const trainingTools = new Set([
  "training_checkpoint", "training_artifact", "training_status", "training_cancel",
  "training_submit", "training_prepare", "training_preview", "training_list",
  "training_inspect", "training_register",
]);
const pollableTrainingStates = new Set(TRAINING_RECONCILIATION_STATES.filter((state) =>
  !TRAINING_TERMINAL_STATES.includes(state)));
const trainingResponseStates = new Set([
  ...TRAINING_RECONCILIATION_STATES.filter((state) => state !== "dispatching"), "uncertain",
]);

export function isTrainingTool(name) {
  return trainingTools.has(name);
}

/** Route the owner training lifecycle behind one domain boundary. */
export async function handleTrainingTool(name, args, { env, owner, delegate, isConfigured, getSourceToken }) {
  if (name === "training_checkpoint") {
    const local = await trainingPlanState(env, owner, args.run_id);
    const timeoutRecovery = local.machine_state.state === "failed" &&
      local.machine_state.failure_code === "TRAINING_RUNTIME_LIMIT";
    if (local.machine_state.state !== "succeeded" && !timeoutRecovery) {
      throw new Error("RESULT_NOT_READY");
    }
    const approvedPlan = await loadApprovedTrainingPlan(env.DB, owner, args.run_id,
      local.machine_state.plan_fingerprint);
    const remote = await delegate(env, owner, name, {
      ...args, plan_fingerprint: local.machine_state.plan_fingerprint, approved_plan: approvedPlan,
    });
    if (["not_found", "uncertain", "checkpoint_not_ready"].includes(remote?.state)) throw new Error("RESULT_NOT_READY");
    if (remote?.state !== "succeeded" || !remote.checkpoint_chunk) throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
    return { schema_version: 2, status: "ok", human_summary: "チェックポイントの一部を取得しました。",
      machine_state: { run_id: args.run_id, ...remote.checkpoint_chunk },
      next_allowed_actions: remote.checkpoint_chunk.eof ? [] : ["training_checkpoint"], blocking_reason: null };
  }
  if (name === "training_artifact") {
    const local = await trainingPlanState(env, owner, args.run_id);
    if (local.machine_state.state !== "succeeded") {
      throw new Error("RESULT_NOT_READY");
    }
    const approvedPlan = await loadApprovedTrainingPlan(env.DB, owner, args.run_id,
      local.machine_state.plan_fingerprint);
    const remote = await delegate(env, owner, name, {
      ...args, plan_fingerprint: local.machine_state.plan_fingerprint, approved_plan: approvedPlan,
    });
    if (["not_found", "uncertain", "artifact_not_ready"].includes(remote?.state)) throw new Error("RESULT_NOT_READY");
    if (remote?.state !== "succeeded" || !remote.artifact_chunk) throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
    return { schema_version: 2, status: "ok", human_summary: "宣言済み成果物の一部を取得しました。",
      machine_state: { run_id: args.run_id, ...remote.artifact_chunk },
      next_allowed_actions: remote.artifact_chunk.eof ? [] : ["training_artifact"], blocking_reason: null };
  }
  if (name === "training_status" || name === "training_cancel") {
    const local = await trainingPlanState(env, owner, args.run_id, name === "training_cancel", isConfigured);
    if (!pollableTrainingStates.has(local.machine_state.state)) return local;
    const approvedPlan = await loadApprovedTrainingPlan(env.DB, owner, args.run_id,
      local.machine_state.plan_fingerprint);
    let remote;
    try {
      remote = await delegate(env, owner, name, {
        run_id: args.run_id, plan_fingerprint: local.machine_state.plan_fingerprint, approved_plan: approvedPlan,
      });
    } catch (error) {
      if (name === "training_status" && local.machine_state.state !== "dispatching") {
        return { ...local,
          human_summary: "保存済みのModal状態を返しました。providerへの再照合に失敗したため、同じrunの記録とcleanup状態は未変更です。",
          machine_state: { ...local.machine_state, provider_refresh_error: "PROVIDER_STATUS_UNAVAILABLE" },
          next_allowed_actions: ["training_status"],
          blocking_reason: local.machine_state.state === "cleanup_pending" ? "CLEANUP_UNCONFIRMED" : "PROVIDER_STATUS_UNAVAILABLE" };
      }
      throw error;
    }
    if (remote?.cleanup_state !== undefined && remote?.cleanup !== undefined &&
        remote.cleanup_state !== remote.cleanup) {
      throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
    }
    const adapterOutcomeUnknown = remote?.state === "not_found" || remote?.state === "uncertain";
    const providerState = adapterOutcomeUnknown ? "uncertain" : remote?.state;
    const terminalProviderState = TRAINING_TERMINAL_STATES.includes(providerState);
    const reportedCleanup = remote?.cleanup_state || remote?.cleanup || "unknown";
    const terminalProjection = projectTerminalTrainingObservation(providerState, reportedCleanup,
      terminalProviderState && reportedCleanup === "confirmed");
    const cleanupConfirmed = terminalProviderState && terminalProjection?.cleanup_state === "confirmed";
    // A provider's execution may have ended while its resource is still live.
    // Keep the public run non-terminal until cleanup has been verified so the
    // caller can only reconcile the same run, not collect results or resubmit.
    const cleanupUnconfirmed = terminalProjection?.state === "cleanup_pending";
    const state = terminalProjection?.state || providerState;
    if (!trainingResponseStates.has(state)) {
      throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
    }
    const nextActions = TRAINING_CANCELLABLE_STATES.includes(state) ? ["training_status", "training_cancel"]
      : state === "cleanup_pending" ? ["training_status"]
      : ["cancel_requested", "uncertain"].includes(state) ? ["training_status"]
      : state === "succeeded" || remote.failure_code === "TRAINING_RUNTIME_LIMIT" ? ["training_checkpoint"] : [];
    if (state === "succeeded" && Array.isArray(remote.artifacts) && remote.artifacts.length > 0) {
      nextActions.push("training_artifact");
    }
    const persistedResult = terminalProviderState ? { ...remote,
      execution_kind: local.machine_state.execution_kind || "map_training",
      ...(cleanupConfirmed ? { cleanup_state: "confirmed" }
        : { cleanup_state: remote?.cleanup_state || remote?.cleanup || "unknown" }) } : remote;
    const persisted = terminalProviderState
      ? await persistTrainingTerminalResult(env.DB, owner, args.run_id,
        local.machine_state.plan_fingerprint, persistedResult, Math.floor(Date.now() / 1000))
      : TRAINING_OBSERVATION_STATES.includes(state)
        ? await persistTrainingObservation(env.DB, owner, args.run_id,
          local.machine_state.plan_fingerprint, { ...remote, state }, Math.floor(Date.now() / 1000))
        : true;
    if (!persisted && (cleanupConfirmed || cleanupUnconfirmed || TRAINING_OBSERVATION_STATES.includes(state))) {
      const latest = await trainingPlanState(env, owner, args.run_id, false, isConfigured);
      const latestState = latest.machine_state.state;
      const latestCleanup = latest.machine_state.cleanup_state || "unknown";
      const remoteCleanup = remote?.cleanup_state || remote?.cleanup || "unknown";
      const latestIsAhead = TRAINING_RECONCILIATION_ORDER[latestState] > TRAINING_RECONCILIATION_ORDER[state] ||
        (latestState === state && TRAINING_CLEANUP_ORDER[latestCleanup] > TRAINING_CLEANUP_ORDER[remoteCleanup]);
      const terminalAlreadyPersisted = TRAINING_TERMINAL_STATES.includes(latestState) ||
        (latestState === "cleanup_pending" && terminalProviderState);
      if (latest.machine_state.plan_fingerprint === local.machine_state.plan_fingerprint &&
          (latestIsAhead || terminalAlreadyPersisted)) {
        return { ...latest,
          human_summary: "状態照合中に保存内容が更新されたため、同じrunの最新の永続状態を返しました。",
          machine_state: { ...latest.machine_state, provider_observation_persisted: false },
        };
      }
    }
    if ((cleanupConfirmed || cleanupUnconfirmed || TRAINING_OBSERVATION_STATES.includes(state)) && !persisted) {
      throw new Error("TRAINING_RESULT_PERSIST_FAILED");
    }
    const confirmedSnapshot = cleanupConfirmed
      ? await trainingPlanState(env, owner, args.run_id, false, isConfigured) : null;
    if (cleanupConfirmed && (confirmedSnapshot.machine_state.plan_fingerprint !== local.machine_state.plan_fingerprint ||
        confirmedSnapshot.machine_state.cleanup_state !== "confirmed")) {
      throw new Error("TRAINING_RESULT_PERSIST_FAILED");
    }
    // Provider responses are untrusted and may contain checkpoint URLs,
    // artifact references, metrics, or logs before resource cleanup is known.
    // Do not expose any provider payload until cleanup has been confirmed and
    // the bounded result has been durably persisted.
    const publicProviderState = cleanupConfirmed ? confirmedSnapshot.machine_state
      : cleanupUnconfirmed ? {
        ...terminalProjection,
      }
      : adapterOutcomeUnknown ? {
        state: "uncertain",
        provider_resource_created: "unknown",
        cleanup_state: "unknown",
      } : {
        state,
        cleanup_state: remote?.cleanup_state || remote?.cleanup || "unknown",
        ...(typeof remote?.failure_code === "string" ? { failure_code: remote.failure_code } : {}),
      };
    return { ...local, human_summary: adapterOutcomeUnknown
        ? "Modalの実行結果を確定できないため、provider resource・cleanup状態は不明です。二重実行を避けて同じrunの照合を続けます。"
        : cleanupUnconfirmed
        ? "実行処理は終了していますが、provider resourceのcleanupは未確認です。同じrunの状態照合を続けます。"
        : "Modalの学習実行状態です。",
      machine_state: { ...local.machine_state, ...publicProviderState, state,
        ...(cleanupUnconfirmed ? { execution_state: providerState,
          cleanup_state: terminalProjection.cleanup_state } : {}),
        ...(adapterOutcomeUnknown ? { provider_resource_created: "unknown", cleanup_state: "unknown" } : {}),
        ...(cleanupConfirmed ? { cleanup_state: "confirmed" } : {}) },
      next_allowed_actions: cleanupConfirmed ? confirmedSnapshot.next_allowed_actions : nextActions,
      ...(adapterOutcomeUnknown ? { blocking_reason: "SUBMISSION_OUTCOME_UNCONFIRMED" }
        : cleanupUnconfirmed ? { blocking_reason: "CLEANUP_UNCONFIRMED" } : {}) };
  }
  if (name === "training_submit") return submitTrainingPlan(env, owner, args, delegate,
    isConfigured, getSourceToken);
  if (name === "training_prepare") return prepareTrainingPlan(env, owner, args, getSourceToken, isConfigured);
  if (name === "training_preview") return previewTrainingPlan(env, owner, args, getSourceToken);
  if (name === "training_list") return listTrainingSources(env.DB, owner, env);
  if (name === "training_inspect") return inspectTrainingSource(env, owner, args.registration_id,
    getSourceToken, ownerTrainingExecutionConfig(env));
  if (name === "training_register") {
    const repository = parseTrainingRepository(args.repository);
    const isMap = repository === MAP_TRAINING_REPOSITORY;
    let installationToken = null;
    if (!isMap && (args.dataset !== undefined || args.run_name !== undefined || args.steps !== undefined)) {
      return registerTrainingSource(env.DB, owner, args);
    }
    if (!isMap) installationToken = await getSourceToken(repository);
    if (!isMap && args.commit !== undefined) {
      await verifyGithubCommit(repository, args.commit, fetch, installationToken);
    }
    const resolver = (slug) => resolvePublicDefaultBranchCommit(slug, fetch, installationToken);
    return registerTrainingSource(env.DB, owner, args, { resolveCommit: resolver });
  }
  throw new Error("TRAINING_TOOL_NOT_SUPPORTED");
}
