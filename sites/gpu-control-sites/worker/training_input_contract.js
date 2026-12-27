import {validPrepaidInput} from './owner_runpod_prepaid.js';
import { MAP_TRAINING_MAX_COST_MICROUSD, MAP_TRAINING_MAX_RUNTIME_SECONDS } from "./training_policy.js";
import { MAP_TRAINING_REPOSITORY, validGithubBranch } from "./training_source.js";
import { mapTrainingConfiguration } from "./map_training_configuration.js";
import { MAX_EXPERIMENT_ARTIFACT_CHUNK_BYTES } from "./artifact_transfer_policy.js";
import { validRunLabel } from "./experiment_run_context.js";
import { evaluationManifest, NO_WHEELS } from "./standalone_evaluation.js";
import { validRelativePythonPath } from "./training_contract.js";

function randomHex(byteLength) {
  const bytes = crypto.getRandomValues(new Uint8Array(byteLength));
  return [...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** Apply defaults that belong to a named training operation before validation. */
export function normalizeTrainingArguments(name, input, env) {
  const args = { ...input };
  const canonicalRepository = typeof args.repository === "string"
    ? args.repository.replace(/^https:\/\/github\.com\//i, "").toLowerCase() : "";
  if (name === "training_register" && !["kaggle", "huggingface_space", "runpod_gpu"].includes(args.provider) &&
      args.commit === undefined && args.branch === undefined &&
      canonicalRepository === MAP_TRAINING_REPOSITORY) {
    args.commit = mapTrainingConfiguration(env).source_sha;
  }
  // Non-Space evaluations require explicit runtime and spending limits.
  // Missing or conflicting inputs remain unknown keys and fail validation.
  if ((name === "training_preview" || name === "training_prepare") &&
      validRelativePythonPath(args.evaluation_entrypoint) &&
      !["experiment_manifest", "dependency_lock_text", "source_run_id", "execution_spec_id",
        "kaggle_runtime_package_names"].some(key => Object.hasOwn(args, key))) {
    const runtime = args.runtime_seconds, cost = args.max_cost_microusd;
    const hf = args.provider === "huggingface_space" && (cost === undefined || cost === 0) &&
      (runtime === undefined || (Number.isSafeInteger(runtime) && runtime >= 1 && runtime <= 60));
    const cuda = Number.isSafeInteger(runtime) && runtime >= 120 && runtime <= 3000 &&
      ((args.provider === "kaggle" && cost === 0) ||
       (args.provider === "runpod_gpu" && Number.isSafeInteger(cost) && cost > 0 && cost <= 1_000_000));
    if (hf || cuda) {
      args.experiment_manifest = evaluationManifest(args.provider,args.evaluation_entrypoint,env?.OWNER_RUNPOD_GPU_PROFILE);
      args.dependency_lock_text = NO_WHEELS;
      args.runtime_seconds ??= 30;
      delete args.evaluation_entrypoint;
    }
  }
  // A duration alone must never grant a positive spend allowance.
  if ((name === "training_preview" || name === "training_prepare") &&
      args.provider === "huggingface_space" && args.runtime_seconds !== undefined &&
      args.max_cost_microusd === undefined) args.max_cost_microusd = 0;
  if (name === "training_prepare" && args.idempotency_key === undefined) {
    args.idempotency_key = `map-${randomHex(16)}`;
  }
  return args;
}

/** Validate only the owner-scoped training MCP tools. */
export function validTrainingToolArguments(name, args, env) {
  if (name === "training_checkpoint") return Object.keys(args).sort().join(",") === "max_bytes,offset,run_id" &&
    typeof args.run_id === "string" && /^[0-9a-f]{32}$/.test(args.run_id) &&
    Number.isSafeInteger(args.offset) && args.offset >= 0 &&
    Number.isSafeInteger(args.max_bytes) && args.max_bytes >= 1 &&
    args.max_bytes <= MAX_EXPERIMENT_ARTIFACT_CHUNK_BYTES;
  if (name === "training_artifact") return Object.keys(args).sort().join(",") === "artifact_id,max_bytes,offset,run_id" &&
    typeof args.run_id === "string" && /^[0-9a-f]{32}$/.test(args.run_id) &&
    typeof args.artifact_id === "string" && /^[0-9a-f]{64}$/.test(args.artifact_id) &&
    Number.isSafeInteger(args.offset) && args.offset >= 0 &&
    Number.isSafeInteger(args.max_bytes) && args.max_bytes >= 1 &&
    args.max_bytes <= MAX_EXPERIMENT_ARTIFACT_CHUNK_BYTES;
  if (name === "training_submit") return Object.keys(args).sort().join(",") === "approved_plan,plan_fingerprint,run_id" &&
    typeof args.run_id === "string" && /^[0-9a-f]{32}$/.test(args.run_id) &&
    typeof args.plan_fingerprint === "string" && /^[0-9a-f]{64}$/.test(args.plan_fingerprint) &&
    args.approved_plan && typeof args.approved_plan === "object" && !Array.isArray(args.approved_plan) &&
    Object.keys(args.approved_plan).length <= 36;
  if (name === "training_prepare") {
    const { idempotency_key: key, run_label: runLabel, expected_space_revision: revision, runpod_prepaid_exposure_microusd: exposure, ...inputs } = args;
    if (!validPrepaidInput(inputs,exposure)) return false;
    if (revision !== undefined && (inputs.provider !== 'huggingface_space' ||
        typeof revision !== 'string' || !/^[a-f0-9]{40}$/.test(revision))) return false;
    return typeof key === "string" && /^[A-Za-z0-9_-]{16,128}$/.test(key) &&
      (runLabel === undefined || validRunLabel(runLabel)) &&
      validTrainingToolArguments("training_preview", inputs, env);
  }
  if (name === "training_preview") {
    const provider = args.provider;
    if (provider !== undefined && !["modal", "kaggle", "huggingface_space", "runpod_gpu"].includes(provider)) return false;
    if (args.experiment_manifest !== undefined || args.dependency_lock_text !== undefined) {
      if (!['kaggle','huggingface_space','runpod_gpu'].includes(provider) || !args.experiment_manifest ||
          typeof args.experiment_manifest !== 'object' || Array.isArray(args.experiment_manifest) ||
          typeof args.dependency_lock_text !== 'string' ||
          new TextEncoder().encode(args.dependency_lock_text).length < 1 ||
          new TextEncoder().encode(args.dependency_lock_text).length > 32768) return false;
      let json; try { json=JSON.stringify(args.experiment_manifest); } catch { return false; }
      if (new TextEncoder().encode(json).length > 8192) return false;
      const {experiment_manifest:_manifest,dependency_lock_text:_lock,...remaining}=args;
      args=remaining;
    }
    if (args.kaggle_runtime_package_names !== undefined) {
      const names=args.kaggle_runtime_package_names;
      if (provider !== 'kaggle' || !Array.isArray(names) || names.length < 1 || names.length > 32 ||
          new Set(names).size !== names.length || names.some((name) => typeof name !== 'string' ||
            name.length > 128 || !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(name))) return false;
      const {kaggle_runtime_package_names: _names,...remaining}=args;
      args=remaining;
    }
    if (args.source_run_id !== undefined) {
      if (provider !== 'huggingface_space' || typeof args.source_run_id !== 'string' ||
          !/^[a-f0-9]{32}$/.test(args.source_run_id)) return false;
      const { source_run_id: _sourceRunId, ...remaining } = args;
      args = remaining;
    }
    if (provider !== undefined) {
      const { provider: _provider, ...remaining } = args;
      args = remaining;
    }
    const freeProvider = provider === "kaggle" || provider === "huggingface_space";
    const keys = Object.keys(args).sort().join(",");
    const byRegistration = keys === "registration_id" &&
      typeof args.registration_id === "string" && /^[0-9a-f]{32}$/.test(args.registration_id);
    const bySpec = keys === "execution_spec_id,max_cost_microusd,registration_id,runtime_seconds" &&
      typeof args.execution_spec_id === "string" && /^[0-9a-f]{32}$/.test(args.execution_spec_id) &&
      typeof args.registration_id === "string" && /^[0-9a-f]{32}$/.test(args.registration_id);
    const byId = keys === "max_cost_microusd,registration_id,runtime_seconds" &&
      typeof args.registration_id === "string" && /^[0-9a-f]{32}$/.test(args.registration_id);
    const bySource = keys === "commit,max_cost_microusd,repository,runtime_seconds" &&
      typeof args.repository === "string" && args.repository.length <= 159 &&
      typeof args.commit === "string" && args.commit.length === 40;
    if (byRegistration) return true;
    return (byId || bySource || bySpec) &&
      (!bySpec || ["kaggle", "huggingface_space", "runpod_gpu"].includes(provider) || (args.runtime_seconds === MAP_TRAINING_MAX_RUNTIME_SECONDS &&
        args.max_cost_microusd <= MAP_TRAINING_MAX_COST_MICROUSD)) &&
      Number.isSafeInteger(args.runtime_seconds) &&
      args.runtime_seconds >= (freeProvider ? 1 : 120) && args.runtime_seconds <= 3000 &&
      Number.isSafeInteger(args.max_cost_microusd) && args.max_cost_microusd >= (freeProvider ? 0 : 1) &&
      args.max_cost_microusd <= 1_000_000;
  }
  if (name === "training_list") return Object.keys(args).length === 0;
  if (name === "training_inspect") return Object.keys(args).join(",") === "registration_id" &&
    typeof args.registration_id === "string" && /^[0-9a-f]{32}$/.test(args.registration_id);
  if (name === "training_register") {
    const mapConfig = mapTrainingConfiguration(env);
    const keys = Object.keys(args);
    const allowed = new Set(["repository", "commit", "branch", "dataset", "run_name", "steps", "provider"]);
    const canonicalRepository = typeof args.repository === "string"
      ? args.repository.replace(/^https:\/\/github\.com\//i, "").toLowerCase() : "";
    const hasPinnedMapCommit = args.commit === mapConfig.source_sha &&
      canonicalRepository === MAP_TRAINING_REPOSITORY;
    return keys.includes("repository") && keys.every((key) => allowed.has(key)) &&
      (args.provider === undefined || ["modal", "kaggle", "huggingface_space", "runpod_gpu"].includes(args.provider)) &&
      (!["kaggle", "huggingface_space", "runpod_gpu"].includes(args.provider) ||
        (args.dataset === undefined && args.run_name === undefined && args.steps === undefined)) &&
      typeof args.repository === "string" && args.repository.length <= 159 &&
      (args.branch === undefined || validGithubBranch(args.branch)) && !(args.branch !== undefined && args.commit !== undefined) &&
      (args.commit === undefined || (typeof args.commit === "string" && /^[0-9a-f]{40}$/.test(args.commit)) || hasPinnedMapCommit) &&
      (args.dataset === undefined || (typeof args.dataset === "string" &&
        /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/.test(args.dataset))) &&
      (args.run_name === undefined || (typeof args.run_name === "string" &&
        /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/.test(args.run_name))) &&
      (args.steps === undefined || (Number.isSafeInteger(args.steps) && args.steps >= 1 && args.steps <= 100000));
  }
  if (name === 'training_status' && args.saved_only === true)
    return Object.keys(args).sort().join(',') === 'run_id,saved_only' &&
      typeof args.run_id === 'string' && /^[0-9a-f]{32}$/.test(args.run_id);
  if (name === 'training_status' && args.reconcile_hf_cleanup === true)
    return Object.keys(args).sort().join(',') === 'reconcile_hf_cleanup,run_id' &&
      typeof args.run_id === 'string' && /^[0-9a-f]{32}$/.test(args.run_id);
  if (["training_status", "training_cancel", "training_checkpoint_export"].includes(name)) return Object.keys(args).join(",") === "run_id" &&
    typeof args.run_id === "string" && /^[0-9a-f]{32}$/.test(args.run_id);
  return false;
}
