import { prepareRunpodExperiment, RUNPOD_WORKLOAD } from "./runpod_plan.js";
import { registeredPrepareArguments, resolveZeroGpuPrepare } from "./registered_prepare.js";
import { WORKLOADS } from "./workload_registry.js";
import { validGatewayPrepare } from "./experiment_input_contract.js";
import { prepareDelegatedExperiment } from "./delegated_experiment_lifecycle.js";
import { prepareModalCpuPlan } from "./prepare_modal_cpu_plan.js";
import { prepareGoogleColabExperiment } from "./google_colab_plan.js";

const ZERO_GPU_WORKLOAD = WORKLOADS.huggingface_evaluation.id;

/**
 * Resolve the canonical prepare path from the authenticated user's request.
 * Provider defaults, source resolution, and route selection stay behind this
 * domain interface; the MCP dispatcher only supplies owner-bound ports.
 */
export async function prepareExperiment(env, owner, args, services) {
  if (args.provider === "google_colab") {
    return prepareGoogleColabExperiment(env, owner, args, {
      getSourceToken: services.getSourceToken,
    });
  }

  let prepareArgs = args;
  if (args.workload_id === ZERO_GPU_WORKLOAD) {
    prepareArgs = await resolveZeroGpuPrepare(env, owner, args);
    if (!prepareArgs) {
      return {
        schema_version: 2,
        status: "blocked",
        human_summary: "指定された所有者のKaggle実行から、cleanup済みの固定artifact参照を解決できませんでした。Kaggle run IDを確認してください。",
        machine_state: { workload: ZERO_GPU_WORKLOAD, source_run_id: args.source_run_id },
        next_allowed_actions: ["experiment_list"],
        blocking_reason: "KAGGLE_ARTIFACT_REFERENCE_UNAVAILABLE",
      };
    }
  } else if (args.workload_id) {
    prepareArgs = registeredPrepareArguments(args, env);
    if (!prepareArgs) throw new Error("REGISTERED_WORKLOAD_DEFAULTS_UNAVAILABLE");
  }

  if (prepareArgs.workload === RUNPOD_WORKLOAD) {
    return prepareRunpodExperiment(env, owner, prepareArgs);
  }
  if (validGatewayPrepare(prepareArgs)) {
    return prepareDelegatedExperiment(env, owner, prepareArgs, {
      modalGpuProviderEvidence: services.modalGpuProviderEvidence,
    });
  }
  return prepareModalCpuPlan(env, owner, prepareArgs);
}
