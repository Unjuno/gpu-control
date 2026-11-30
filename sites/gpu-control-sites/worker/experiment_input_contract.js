import { WORKLOADS, WORKLOAD_IDS } from "./workload_registry.js";
import { MAX_EXPERIMENT_ARTIFACT_CHUNK_BYTES } from "./artifact_transfer_policy.js";
import { PROVIDER_ROUTES, PROVIDER_ROUTE_IDS } from "./provider_catalog.js";
import { RUNPOD_WORKLOAD, validRunpodApprovedPlan, validRunpodPrepare } from "./runpod_plan.js";
import { canonicalJson } from "./canonical_json.js";
import { validGoogleColabApprovedPlan, validGoogleColabPrepare } from "./google_colab_plan.js";
import { validTrainingToolArguments } from "./training_input_contract.js";
import { modalCpuConfiguration } from "./modal_cpu_configuration.js";
import { isLowercaseHex, lowercaseHexFragment } from "./hex.js";
import { PUBLIC_RUN_STATES } from "./provider_lifecycle_contract.js";
import { PROVIDER_ADAPTER_PLAN_FIELDS, PROVIDER_ADAPTER_PLAN_SCHEMA_VERSION } from "./provider_adapter_plan_contract.js";
import {
  PROVIDER_ARTIFACT_PARAMETER_FIELDS, PROVIDER_ARTIFACT_PATH_PATTERN,
  PROVIDER_ARTIFACT_REPOSITORY_ID_PATTERN, PROVIDER_ARTIFACT_REVISION_PATTERN,
  PROVIDER_ARTIFACT_SHA256_PATTERN,
} from "./provider_artifact_contract.js";

// Keep the established import contract while training argument defaults live
// beside the training tool validators.
export { normalizeTrainingArguments } from "./training_input_contract.js";

const WORKLOAD = WORKLOADS.tiny_stories.id;
const KAGGLE_WORKLOAD = WORKLOADS.kaggle_training.id;
const ZERO_GPU_WORKLOAD = WORKLOADS.huggingface_evaluation.id;
const MODAL_GPU_WORKLOAD = WORKLOADS.modal_gpu_canary.id;
const ORBITUNE_REPOSITORY = WORKLOADS.kaggle_training.repository;
const ORBITUNE_SOURCE_SHA = WORKLOADS.kaggle_training.source_sha;
const GPU_CONTROL_REPOSITORY = WORKLOADS.modal_gpu_canary.repository;
const MODAL_GPU_SOURCE_SHA = WORKLOADS.modal_gpu_canary.source_sha;
const MODAL_SANDBOX_COST_CEILING_USD = WORKLOADS.tiny_stories.cost_ceiling_usd;
const MODAL_MAX_RUNTIME_SECONDS = WORKLOADS.tiny_stories.runtime_seconds;
const MODAL_SANDBOX_CPU_LIMIT_CORES = 1;
const MODAL_SANDBOX_MEMORY_LIMIT_MIB = 512;

function canonical(value) { return canonicalJson(value, "INVALID_ARGUMENTS"); }

export function validPlan(input, env) {
  const modalCpu = modalCpuConfiguration(env);
  return input && typeof input === "object" && !Array.isArray(input) &&
    Object.keys(input).sort().join(",") === "commit,idempotency_key,max_cost_usd,parameters,repository,runtime_seconds,workload" &&
    input.workload === WORKLOAD &&
    typeof input.repository === "string" && /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(input.repository) &&
    typeof input.commit === "string" && isLowercaseHex(input.commit, 20) &&
    modalCpu.image_digest !== null && input.repository === modalCpu.repository && input.commit === modalCpu.source_sha &&
    input.max_cost_usd === MODAL_SANDBOX_COST_CEILING_USD && Number.isInteger(input.runtime_seconds) && input.runtime_seconds >= 1 && input.runtime_seconds <= 30 &&
    input.parameters && !Array.isArray(input.parameters) && Object.keys(input.parameters).sort().join(",") === "max_new_tokens,prompt,seed" &&
    typeof input.parameters.prompt === "string" && input.parameters.prompt.length >= 1 &&
    new TextEncoder().encode(input.parameters.prompt).byteLength <= 128 &&
    new TextDecoder().decode(new TextEncoder().encode(input.parameters.prompt)) === input.parameters.prompt &&
    !/[\u0000-\u001f\u007f]/.test(input.parameters.prompt) &&
    Number.isInteger(input.parameters.max_new_tokens) && input.parameters.max_new_tokens >= 1 && input.parameters.max_new_tokens <= 32 &&
    Number.isInteger(input.parameters.seed) && input.parameters.seed >= 1 && input.parameters.seed <= 1000000 &&
    typeof input.idempotency_key === "string" && /^[A-Za-z0-9_.:-]{8,128}$/.test(input.idempotency_key);
}

export function validRegisteredPrepare(input) {
  if (!input || typeof input !== "object" || Array.isArray(input) ||
      !["workload_id", "idempotency_key,workload_id"].includes(Object.keys(input).sort().join(",")) ||
      (input.idempotency_key !== undefined && (typeof input.idempotency_key !== "string" || !/^[A-Za-z0-9_.:-]{8,128}$/.test(input.idempotency_key)))) return false;
  return WORKLOAD_IDS.includes(input.workload_id);
}

export function validRegisteredZeroGpuPrepare(input) {
  return input && typeof input === "object" && !Array.isArray(input) &&
    ["workload_id", "idempotency_key,workload_id", "idempotency_key,source_run_id,workload_id", "source_run_id,workload_id"].includes(Object.keys(input).sort().join(",")) &&
    (input.idempotency_key === undefined || (typeof input.idempotency_key === "string" && /^[A-Za-z0-9_.:-]{8,128}$/.test(input.idempotency_key))) &&
    input.workload_id === ZERO_GPU_WORKLOAD &&
    (input.source_run_id === undefined || (typeof input.source_run_id === "string" && isLowercaseHex(input.source_run_id, 16)));
}



export function safeJson(value) {
  try { return typeof value === "string" ? JSON.parse(value) : null; } catch { return null; }
}

export function validGatewayPrepare(input) {
  if (!input || typeof input !== "object" || Array.isArray(input) ||
      !["commit,idempotency_key,max_cost_usd,parameters,repository,runtime_seconds,workload",
        "commit,idempotency_key,max_cost_usd,parameters,repository,runtime_seconds,source_run_id,workload"].includes(Object.keys(input).sort().join(",")) ||
      typeof input.idempotency_key !== "string" || !/^[A-Za-z0-9_.:-]{8,128}$/.test(input.idempotency_key) ||
      typeof input.max_cost_usd !== "string" ||
      !Number.isSafeInteger(input.runtime_seconds) || !input.parameters ||
      typeof input.parameters !== "object" || Array.isArray(input.parameters)) return false;
  if (input.source_run_id !== undefined && input.workload !== ZERO_GPU_WORKLOAD) return false;
  if (input.workload === MODAL_GPU_WORKLOAD) {
    return input.repository === GPU_CONTROL_REPOSITORY && input.commit === MODAL_GPU_SOURCE_SHA &&
      input.max_cost_usd === WORKLOADS.modal_gpu_canary.cost_ceiling_usd &&
      input.runtime_seconds === WORKLOADS.modal_gpu_canary.runtime_seconds &&
      Object.keys(input.parameters).length === 0;
  }
  if (input.repository !== ORBITUNE_REPOSITORY || input.commit !== ORBITUNE_SOURCE_SHA ||
      !/^0(?:\.0{1,6})?$/.test(input.max_cost_usd)) return false;
  if (input.workload === KAGGLE_WORKLOAD) {
    return input.runtime_seconds >= 1 && input.runtime_seconds <= WORKLOADS.kaggle_training.runtime_seconds &&
      Object.keys(input.parameters).length === 0;
  }
  if (input.workload !== ZERO_GPU_WORKLOAD || input.runtime_seconds < 1 || input.runtime_seconds > WORKLOADS.huggingface_evaluation.runtime_seconds ||
      Object.keys(input.parameters).sort().join(",") !== [...PROVIDER_ARTIFACT_PARAMETER_FIELDS].sort().join(",")) return false;
  if (input.source_run_id !== undefined && (typeof input.source_run_id !== "string" || !isLowercaseHex(input.source_run_id, 16))) return false;
  const parameters = input.parameters;
  return parameters.artifact_repo_id === WORKLOADS.huggingface_evaluation.artifact_repository &&
    new RegExp(PROVIDER_ARTIFACT_REPOSITORY_ID_PATTERN).test(parameters.artifact_repo_id) &&
    typeof parameters.artifact_revision === "string" && new RegExp(PROVIDER_ARTIFACT_REVISION_PATTERN).test(parameters.artifact_revision) &&
    typeof parameters.artifact_path === "string" &&
      new RegExp(PROVIDER_ARTIFACT_PATH_PATTERN).test(parameters.artifact_path) &&
    typeof parameters.artifact_sha256 === "string" && new RegExp(PROVIDER_ARTIFACT_SHA256_PATTERN).test(parameters.artifact_sha256);
}

function validGatewayPlanCostPolicy(value, definition, isModalGpu) {
  return isModalGpu
    ? value.max_cost_usd === definition.cost_ceiling_usd && value.known_cost_usd === null &&
      value.cost_classification === "PAID_BOUNDED"
    : typeof value.max_cost_usd === "string" && /^0(?:\.0{1,6})?$/.test(value.max_cost_usd) &&
      value.known_cost_usd === "0" &&
      value.cost_classification === "FREE_QUOTA";
}

function validGatewayPlanProviderEvidence(value, isModalGpu) {
  if (isModalGpu) return !!value.provider_evidence &&
    typeof value.provider_evidence === "object" && !Array.isArray(value.provider_evidence);
  return value.provider_evidence === null;
}

function validGatewayPlanRegistration(value, definition) {
  const manifest = definition.adapter_manifest;
  return !!manifest && value.repository === definition.repository && value.source_sha === definition.source_sha &&
    value.provider === manifest.provider && value.image_digest === manifest.image_digest &&
    canonical(value.workload_manifest) === canonical(manifest) && isLowercaseHex(value.owner_binding_sha256, 32);
}

export function validGatewayApprovedPlan(value) {
  if (!value || typeof value !== "object" || Array.isArray(value) ||
      Object.keys(value).sort().join(",") !== [...PROVIDER_ADAPTER_PLAN_FIELDS].sort().join(",") ||
      value.schema_version !== PROVIDER_ADAPTER_PLAN_SCHEMA_VERSION ||
      ![KAGGLE_WORKLOAD, ZERO_GPU_WORKLOAD, MODAL_GPU_WORKLOAD].includes(value.workload)) return false;
  try {
    const encoded = new TextEncoder().encode(canonical(value));
    if (encoded.byteLength < 1 || encoded.byteLength > 12 * 1024) return false;
    const definition = Object.values(WORKLOADS).find((item) => item.id === value.workload);
    if (!definition) return false;
    const isModalGpu = value.workload === MODAL_GPU_WORKLOAD;
    if (!validGatewayPlanRegistration(value, definition) || value.paid_fallback_allowed !== false ||
        !Number.isSafeInteger(value.runtime_seconds) || value.runtime_seconds < 1 ||
        value.runtime_seconds > definition.runtime_seconds ||
        (isModalGpu && value.runtime_seconds !== definition.runtime_seconds) ||
        !validGatewayPlanCostPolicy(value, definition, isModalGpu) ||
        !validGatewayPlanProviderEvidence(value, isModalGpu)) return false;
    return validGatewayPrepare({
      workload: value.workload, repository: value.repository, commit: value.source_sha,
      parameters: value.parameters, runtime_seconds: value.runtime_seconds,
      max_cost_usd: value.max_cost_usd, idempotency_key: "provider-plan-validation",
    });
  } catch { return false; }
}



export function validProviderApprovedPlan(value) {
  return validGatewayApprovedPlan(value) || validRunpodApprovedPlan(value) || validGoogleColabApprovedPlan(value);
}

export function validToolArguments(name, args, env) {
  if (typeof name === "string" && name.startsWith("training_")) return validTrainingToolArguments(name, args, env);
  if (["github_connection_start", "github_connection_status", "github_connection_disconnect",
    "github_repositories", "colab_connection_start", "colab_connection_status",
    "colab_connection_disconnect", "colab_capabilities"].includes(name)) return Object.keys(args).length === 0;
  if (name === "experiment_prepare") return validGoogleColabPrepare(args) || validPlan(args, env) || validRunpodPrepare(args, env) ||
    validGatewayPrepare(args) || validRegisteredPrepare(args) || validRegisteredZeroGpuPrepare(args);
  if (name === "experiment_submit" && args.provider_approved_plan !== undefined) return Object.keys(args).sort().join(",") === "plan_fingerprint,provider_approved_plan,run_id" &&
    typeof args.run_id === "string" && isLowercaseHex(args.run_id, 16) &&
    typeof args.plan_fingerprint === "string" && isLowercaseHex(args.plan_fingerprint, 32) &&
    validProviderApprovedPlan(args.provider_approved_plan);
  if (name === "experiment_submit") return Object.keys(args).sort().join(",") === "approved_plan,plan_fingerprint,run_id" &&
    typeof args.run_id === "string" && isLowercaseHex(args.run_id, 16) &&
    typeof args.plan_fingerprint === "string" && isLowercaseHex(args.plan_fingerprint, 32) &&
    !!args.approved_plan && Object.keys(args.approved_plan).sort().join(",") ===
      "commit,control_function_cost_included,cpu_limit_physical_cores,estimated_sandbox_cost_usd,gpu_allowed,max_cost_usd,max_new_tokens,memory_limit_mib,prompt,repository,runtime_seconds,seed,workload" &&
    args.approved_plan.workload === WORKLOAD &&
    typeof args.approved_plan.repository === "string" && /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(args.approved_plan.repository) &&
    typeof args.approved_plan.commit === "string" && isLowercaseHex(args.approved_plan.commit, 20) &&
    typeof args.approved_plan.prompt === "string" && args.approved_plan.prompt.length >= 1 && args.approved_plan.prompt.length <= 128 &&
    Number.isSafeInteger(args.approved_plan.max_new_tokens) && args.approved_plan.max_new_tokens >= 1 && args.approved_plan.max_new_tokens <= 32 &&
    Number.isSafeInteger(args.approved_plan.seed) && args.approved_plan.seed >= 1 && args.approved_plan.seed <= 1000000 &&
    Number.isSafeInteger(args.approved_plan.runtime_seconds) && args.approved_plan.runtime_seconds >= 1 && args.approved_plan.runtime_seconds <= MODAL_MAX_RUNTIME_SECONDS &&
    typeof args.approved_plan.estimated_sandbox_cost_usd === "string" && /^0\.[0-9]{4,6}$/.test(args.approved_plan.estimated_sandbox_cost_usd) &&
    args.approved_plan.max_cost_usd === MODAL_SANDBOX_COST_CEILING_USD &&
    args.approved_plan.cpu_limit_physical_cores === MODAL_SANDBOX_CPU_LIMIT_CORES &&
    args.approved_plan.memory_limit_mib === MODAL_SANDBOX_MEMORY_LIMIT_MIB &&
    args.approved_plan.gpu_allowed === false && args.approved_plan.control_function_cost_included === false;
  if (name === "experiment_provider_health") return Object.keys(args).sort().join(",") === "plan_fingerprint,run_id" &&
    typeof args.run_id === "string" && isLowercaseHex(args.run_id, 16) &&
    typeof args.plan_fingerprint === "string" && isLowercaseHex(args.plan_fingerprint, 32);
  if (["experiment_capabilities", "experiment_reconcile"].includes(name)) return Object.keys(args).length === 0;
  if (name === "experiment_list") return Object.keys(args).every((key) =>
      ["workload", "provider", "state", "limit", "cursor"].includes(key)) &&
    (args.workload === undefined || WORKLOAD_IDS.includes(args.workload)) &&
    (args.provider === undefined || [...PROVIDER_ROUTE_IDS, "retired_local_runner", "unknown"].includes(args.provider)) &&
    (args.state === undefined || PUBLIC_RUN_STATES.includes(args.state)) &&
    (args.limit === undefined || (Number.isSafeInteger(args.limit) && args.limit >= 1 && args.limit <= 50)) &&
    (args.cursor === undefined || (typeof args.cursor === "string" &&
      new RegExp(`^[0-9]{1,12}:${lowercaseHexFragment(16)}$`).test(args.cursor)));
  if (["experiment_status", "experiment_result", "experiment_cancel"].includes(name)) return Object.keys(args).join(",") === "run_id" &&
    typeof args.run_id === "string" && isLowercaseHex(args.run_id, 16);
  if (name === "experiment_artifact") return Object.keys(args).sort().join(",") === "artifact_id,max_bytes,offset,run_id" &&
    typeof args.run_id === "string" && isLowercaseHex(args.run_id, 16) && typeof args.artifact_id === "string" &&
    /^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/.test(args.artifact_id) && Number.isSafeInteger(args.offset) && args.offset >= 0 &&
    Number.isSafeInteger(args.max_bytes) && args.max_bytes >= 1 &&
    args.max_bytes <= MAX_EXPERIMENT_ARTIFACT_CHUNK_BYTES;
  return false;
}

