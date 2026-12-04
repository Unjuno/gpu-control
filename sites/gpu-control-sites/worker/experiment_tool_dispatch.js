import { submitRunpodExperiment, synchronizeRunpodExperiment } from "./runpod_lifecycle.js";
import { reserveProviderBudget } from "./provider_budget_policy.js";
import { getExperimentCapabilities } from "./provider_capabilities.js";
import { modalConfigured } from "./modal_http_client.js";
import { reserveModalStatusCheck, synchronizeModalRun } from "./modal_cpu_lifecycle.js";
import { submitDelegatedExperiment } from "./delegated_experiment_lifecycle.js";
import { maybeDelegateRunTool } from "./delegated_experiment_operations.js";
import { providerHealthDiagnostic } from "./provider_health_diagnostic.js";
import { listExperiments } from "./experiment_list.js";
import { readExperimentStatus } from "./experiment_status.js";
import { cancelLocalRun } from "./local_run_cancellation.js";
import { reconcileProviderRuns } from "./run_reconciliation.js";
import { submitModalCpuRun } from "./modal_cpu_submission.js";
import { callProviderAdapterTool, providerAdapterConfigured } from "./provider_adapter_client.js";
import { readRunResultArtifact } from "./run_artifacts.js";
import { validToolArguments } from "./experiment_input_contract.js";
import { readModalGpuProviderEvidence } from "./modal_gpu_policy.js";
import { submitGoogleColabExperiment, googleColabRunTool } from "./google_colab_lifecycle.js";
import { prepareExperiment } from "./experiment_prepare_dispatch.js";

export { readModalGpuProviderEvidence as modalGpuProviderEvidence };

const EXPERIMENT_TOOLS = new Set([
  "experiment_provider_health",
  "experiment_capabilities",
  "experiment_prepare",
  "experiment_submit",
  "experiment_status",
  "experiment_result",
  "experiment_cancel",
  "experiment_reconcile",
  "experiment_artifact",
  "experiment_list",
]);

export function isExperimentTool(name) {
  return EXPERIMENT_TOOLS.has(name);
}

/** Route one authenticated experiment tool call through the provider lifecycle. */
export async function dispatchExperimentTool(name, args, request, env, context, owner, services) {
  if (name === "experiment_provider_health") return providerHealthDiagnostic(env, owner, args.run_id, args.plan_fingerprint);
  if (name === "experiment_capabilities") return getExperimentCapabilities(env, owner, { modalConfigured });
  if (name === "experiment_prepare") {
    return prepareExperiment(env, owner, args, {
      modalGpuProviderEvidence: services.modalGpuProviderEvidence,
      getSourceToken: services.getSourceToken,
    });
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
    const delegated = await maybeDelegateRunTool(env, owner, name, args);
    if (delegated) return delegated;
    return cancelLocalRun(env, owner, args.run_id, { synchronizeRunpod: synchronizeRunpodExperiment });
  }
  if (name === "experiment_reconcile") return reconcileProviderRuns(env, owner, {
    maybeDelegateRunTool, synchronizeRunpod: synchronizeRunpodExperiment, googleColabRunTool,
  });
  if (name === "experiment_artifact") {
    const delegated = await maybeDelegateRunTool(env, owner, name, args);
    if (delegated) return delegated;
    return readRunResultArtifact(env, owner, args);
  }
  if (name === "experiment_list") return listExperiments(env, owner, args);
  return null;
}
