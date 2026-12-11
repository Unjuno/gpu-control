import { handleGithubTool, isGithubTool } from "./github_tools.js";
import { handleGoogleColabTool, isGoogleColabTool } from "./google_colab_tools.js";
import { handleTrainingTool, isTrainingTool } from "./training_tools.js";
import { trainingPlanState } from "./training_plan_state.js";
import { createOwnedRepositoryReadToken } from "./github_app_connection.js";
import { prepareRunpodExperiment, RUNPOD_WORKLOAD } from "./runpod_plan.js";
import { submitRunpodExperiment, synchronizeRunpodExperiment } from "./runpod_lifecycle.js";
import { registeredPrepareArguments, resolveZeroGpuPrepare } from "./registered_prepare.js";
import { WORKLOADS } from "./workload_registry.js";
import { reserveProviderBudget } from "./provider_budget_policy.js";
import { getExperimentCapabilities } from "./provider_capabilities.js";
import { modalConfigured } from "./modal_http_client.js";
import { reserveModalStatusCheck, synchronizeModalRun } from "./modal_cpu_lifecycle.js";
import { maybeDelegateRunTool, prepareDelegatedExperiment, submitDelegatedExperiment } from "./delegated_experiment_lifecycle.js";
import { providerHealthDiagnostic } from "./provider_health_diagnostic.js";
import { prepareModalCpuPlan } from "./prepare_modal_cpu_plan.js";
import { listExperiments } from "./experiment_list.js";
import { readExperimentStatus } from "./experiment_status.js";
import { cancelLocalRun } from "./local_run_cancellation.js";
import { reconcileProviderRuns } from "./run_reconciliation.js";
import { submitModalCpuRun } from "./modal_cpu_submission.js";
import { callProviderAdapterTool, providerAdapterConfigured } from "./provider_adapter_client.js";
import { readRunResultArtifact } from "./run_artifacts.js";
import { validGatewayPrepare, validToolArguments } from "./experiment_input_contract.js";
import { modalGpuWorkloadAdmissionEnabled, readModalGpuProviderEvidence } from "./modal_gpu_policy.js";
import { prepareGoogleColabExperiment } from "./google_colab_plan.js";
import { submitGoogleColabExperiment, googleColabRunTool } from "./google_colab_lifecycle.js";
import { attachRunLabels, persistRunLabel } from "./experiment_run_context.js";
import { sweepExpiredKaggleCache } from "./kaggle_cache_lifecycle.js";

const ZERO_GPU_WORKLOAD = WORKLOADS.huggingface_evaluation.id;
export { readModalGpuProviderEvidence as modalGpuProviderEvidence };

async function isOwnedTrainingRun(env, owner, runId) {
  try {
    const row = await env.DB.prepare(`SELECT id FROM training_plans
      WHERE owner_id=? AND id=? AND dispatch_claimed_at IS NOT NULL LIMIT 1`)
      .bind(owner, runId).first();
    return Boolean(row);
  } catch {
    return false;
  }
}

/**
 * Route one already-authenticated, schema-validated MCP tool call to its domain.
 * HTTP transport and public MCP envelope construction stay in the entrypoint.
 */
export async function dispatchMcpTool(name, args, request, env, context, principal, services) {
  const owner = principal?.owner_id;
  const isPrepare = name === "experiment_prepare" || name === "training_prepare";
  const runLabel = isPrepare ? args?.run_label : undefined;
  const input = isPrepare ? Object.fromEntries(Object.entries(args || {}).filter(([key]) => key !== "run_label")) : args;
  const response = await dispatchMcpToolCore(name, input, request, env, context, principal, services);
  if (!owner || !env?.DB) return response;
  if (isPrepare) {
    const runId = response?.machine_state?.run_id || response?.run_id;
    if (response?.status === "ok" && typeof runId === "string" && /^[0-9a-f]{32}$/.test(runId)) {
      if (runLabel !== undefined) await persistRunLabel(env.DB, owner, runId, runLabel);
      return attachRunLabels(env.DB, owner, response, runId);
    }
    return response;
  }
  return attachRunLabels(env.DB, owner, response, args?.run_id || null);
}

async function dispatchMcpToolCore(name, args, request, env, context, principal, services) {
  const owner = principal?.owner_id;
  if (!owner) throw new Error(principal?.denied === "forbidden" ? "SITE_USER_NOT_AUTHORIZED" : "AUTHENTICATED_SITE_USER_REQUIRED");
  if (!env.DB) return { schema_version: 2, status: "blocked", human_summary: "D1 database is not configured.", machine_state: {}, next_allowed_actions: [], blocking_reason: "D1_NOT_CONFIGURED" };
  if (isGoogleColabTool(name)) return handleGoogleColabTool(name, env, owner);
  if (isGithubTool(name)) return handleGithubTool(name, env, owner);
  if (isTrainingTool(name)) return handleTrainingTool(name, args, { env, owner,
    delegate: callProviderAdapterTool, isConfigured: providerAdapterConfigured,
    getSourceToken: async (repository) => (await createOwnedRepositoryReadToken(env, env.DB, owner, repository)).token });
  if (name === "experiment_provider_health") return providerHealthDiagnostic(env, owner, args.run_id, args.plan_fingerprint);
  if (name === "experiment_capabilities") return getExperimentCapabilities(env, owner, { modalConfigured });
  if (name === "experiment_prepare") {
    if (args.provider === "google_colab") return prepareGoogleColabExperiment(env, owner, args, {
      getSourceToken: async (repository) => (await createOwnedRepositoryReadToken(env, env.DB, owner, repository)).token,
    });
    let prepareArgs = args;
    if (args.workload_id === ZERO_GPU_WORKLOAD) {
      prepareArgs = await resolveZeroGpuPrepare(env, owner, args);
      if (!prepareArgs) return { schema_version: 2, status: "blocked",
        human_summary: "指定された所有者のKaggle実行から、cleanup済みの固定artifact参照を解決できませんでした。Kaggle run IDを確認してください。",
        machine_state: { workload: ZERO_GPU_WORKLOAD, source_run_id: args.source_run_id },
        next_allowed_actions: ["experiment_list"], blocking_reason: "KAGGLE_ARTIFACT_REFERENCE_UNAVAILABLE" };
    } else if (args.workload_id) {
      prepareArgs = registeredPrepareArguments(args, env);
      if (!prepareArgs) throw new Error("REGISTERED_WORKLOAD_DEFAULTS_UNAVAILABLE");
    }
    if (prepareArgs.workload === RUNPOD_WORKLOAD) {
      return prepareRunpodExperiment(env, owner, prepareArgs);
    }
    if (validGatewayPrepare(prepareArgs)) return prepareDelegatedExperiment(env, owner, prepareArgs, {
      modalGpuProviderEvidence: services.modalGpuProviderEvidence,
    });
    return prepareModalCpuPlan(env, owner, prepareArgs);
  }
  if (name === "experiment_submit") {
    if (!validToolArguments(name, args, env)) throw new Error("INVALID_ARGUMENTS");
    if (args.provider_approved_plan?.provider === "google_colab") {
      return submitGoogleColabExperiment(env, owner, args);
    }
    if (args.provider_approved_plan?.provider === "runpod_gpu") {
      return submitRunpodExperiment(env, owner, args, {
        reserveBudget: (input) => reserveProviderBudget(env, input),
        context,
      });
    }
    if (args.provider_approved_plan !== undefined) return submitDelegatedExperiment(env, owner, args, {
      modalGpuProviderEvidence: services.modalGpuProviderEvidence, randomHex: services.randomHex,
    });
    return submitModalCpuRun(env, owner, args, request, {
      randomHex: services.randomHex, authorizationUrl: services.authorizationUrl,
      submitSummary: services.submitSummary, synchronizeModalRun,
    });
  }
  if (name === "experiment_status" || name === "experiment_result") {
    if (await isOwnedTrainingRun(env, owner, args.run_id)) {
      // A previously saved partial result is already the best available
      // answer. Repeated result reads must not repeatedly call the paid
      // provider adapter; experiment_status remains available to refresh it.
      if (name === "experiment_result") {
        const saved = await trainingPlanState(env, owner, args.run_id, false,
          services.trainingAdapterConfigured || providerAdapterConfigured);
        if (saved.machine_state.state === 'cleanup_pending' &&
            saved.machine_state.partial_result_reason === 'CHECKPOINT_EXCEEDS_READ_LIMIT') {
          return { ...saved, status:'pending',
            human_summary:'保存済みmetricsを表示しています。checkpointの完全性、GPU使用、cleanupは未確認です。最新状態はexperiment_statusで確認できます。',
            next_allowed_actions:['experiment_status'], blocking_reason:'CHECKPOINT_VERIFICATION_PENDING' };
        }
      }
      const status = await handleTrainingTool("training_status", args, { env, owner,
        delegate: services.trainingDelegate || callProviderAdapterTool,
        isConfigured: services.trainingAdapterConfigured || providerAdapterConfigured,
        getSourceToken: async (repository) => (await createOwnedRepositoryReadToken(env, env.DB, owner, repository)).token });
      if (name === "experiment_result" && status.machine_state?.partial_result_reason === 'CHECKPOINT_EXCEEDS_READ_LIMIT') {
        return { ...status, status:'pending', human_summary:'metricsは取得済みです。checkpointの完全性、GPU使用、cleanupは未確認です。',
          next_allowed_actions:['experiment_status'], blocking_reason:'CHECKPOINT_VERIFICATION_PENDING' };
      }
      if (name === "experiment_result" && !["succeeded", "completed_gpu_unverified", "failed", "cancelled"].includes(status.machine_state?.state)) {
        return { schema_version: 2, status: "blocked", human_summary: "Training result is not ready yet.",
          machine_state: status.machine_state, next_allowed_actions: ["experiment_status"],
          blocking_reason: "RESULT_NOT_READY" };
      }
      return status;
    }
    const delegated = await maybeDelegateRunTool(env, owner, name, args);
    if (delegated) return delegated;
    return readExperimentStatus(env, owner, name, args, {
      synchronizeRunpod: synchronizeRunpodExperiment,
      modalConfigured,
      reserveModalStatusCheck,
      synchronizeModalRun,
    });
  }
  if (name === "experiment_cancel") {
    if (await isOwnedTrainingRun(env, owner, args.run_id)) return handleTrainingTool("training_cancel", args, { env, owner,
      delegate: services.trainingDelegate || callProviderAdapterTool,
      isConfigured: services.trainingAdapterConfigured || providerAdapterConfigured,
      getSourceToken: async (repository) => (await createOwnedRepositoryReadToken(env, env.DB, owner, repository)).token });
    const delegated = await maybeDelegateRunTool(env, owner, name, args);
    if (delegated) return delegated;
    return cancelLocalRun(env, owner, args.run_id, { synchronizeRunpod: synchronizeRunpodExperiment });
  }
  if (name === "experiment_reconcile") {
    const response=await reconcileProviderRuns(env, owner, {
      maybeDelegateRunTool, synchronizeRunpod: synchronizeRunpodExperiment, googleColabRunTool,
    });
    // Owner-requested maintenance is bounded to one expired cache generation.
    // This does not establish unattended cleanup or enable the cache.
    if (env.OWNER_KAGGLE_PARTIAL_CACHE_ENABLED !== 'true') return response;
    let cleanup='unknown';
    try { cleanup=(await sweepExpiredKaggleCache(env,Math.floor(Date.now()/1000),{owner})).state; }
    catch { /* Preserve reservations when storage or database state is uncertain. */ }
    const pending=['cleanup_pending','writers_pending','unknown'].includes(cleanup);
    return {...response,
      human_summary:pending ? `${response.human_summary} 期限切れキャッシュの削除は未確認です。` : response.human_summary,
      machine_state:{...response.machine_state,expired_cache_cleanup:cleanup}};
  }
  if (name === "experiment_artifact") {
    if (await isOwnedTrainingRun(env, owner, args.run_id)) {
      const checkpoint = args.artifact_id === 'checkpoint';
      if (!checkpoint && !/^[a-f0-9]{64}$/.test(args.artifact_id)) throw new Error('ARTIFACT_NOT_AVAILABLE');
      const trainingName = checkpoint ? 'training_checkpoint' : 'training_artifact';
      const trainingArgs = { run_id: args.run_id, offset: args.offset, max_bytes: args.max_bytes,
        ...(!checkpoint ? { artifact_id: args.artifact_id } : {}) };
      const result = await handleTrainingTool(trainingName, trainingArgs, { env, owner,
        delegate: services.trainingDelegate || callProviderAdapterTool,
        isConfigured: services.trainingAdapterConfigured || providerAdapterConfigured,
        getSourceToken: async (repository) => (await createOwnedRepositoryReadToken(env, env.DB, owner, repository)).token });
      return { ...result, machine_state: { ...result.machine_state, artifact_id: args.artifact_id },
        next_allowed_actions: (result.next_allowed_actions || []).map((action) =>
          action === trainingName ? 'experiment_artifact' : action) };
    }
    const delegated = await maybeDelegateRunTool(env, owner, name, args);
    if (delegated) return delegated;
    return readRunResultArtifact(env, owner, args);
  }
  if (name === "experiment_list") return listExperiments(env, owner, args);
  throw new Error("UNKNOWN_TOOL");
}
