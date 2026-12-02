import { TRAINING_CANCELLABLE_STATES, TRAINING_CLEANUP_ORDER, TRAINING_OBSERVATION_ORDER, TRAINING_OBSERVATION_STATES }
  from "./provider_lifecycle_contract.js";
import { getTrainingAuthorization, supportsMcpTrainingSubmit, trainingAuthorizationUrl } from "./training_authorization.js";
import { assessModalTrainingBudget, readProviderBudgetPolicy } from "./provider_budget_policy.js";
import { readModalGpuWorkloadAdmission } from "./modal_gpu_policy.js";
import { ownerTrainingAdmissionEnabled } from "./training_runtime_profile.js";
import { mapTrainingConfiguration } from "./map_training_configuration.js";
import { encodeHex } from "./hex.js";
import { isTerminalTrainingState, projectTrainingRun } from "./training_run_projection.js";

export async function trainingPlanState(env, owner, runId, cancel = false, isConfigured = () => true) {
  const db = env.DB;
  const mapConfig = mapTrainingConfiguration(env);
  const now = Math.floor(Date.now() / 1000);
  if (cancel) {
    await db.prepare(`UPDATE training_plans SET cancelled_at=?
      WHERE owner_id=? AND id=? AND cancelled_at IS NULL AND dispatch_claimed_at IS NULL AND expires_at>?`)
      .bind(now, owner, runId, now).run();
  }
  const row = await db.prepare(`SELECT fingerprint, plan_json, expires_at, cancelled_at, dispatch_claimed_at, dispatch_rejection,
      cleanup_confirmed_at, provider_result_json, provider_observation_json
    FROM training_plans WHERE owner_id=? AND id=?`).bind(owner, runId).first();
  if (!row) throw new Error("RUN_NOT_FOUND");
  const outcome = projectTrainingRun(row, now);
  const providerResult = outcome.provider_result;
  const observation = outcome.observation;
  const authorization = await getTrainingAuthorization(db, owner, runId, row.fingerprint);
  const state = outcome.state;
  const authorized = state === "prepared" && authorization?.authorized_at !== null &&
    authorization?.authorized_at !== undefined && authorization?.expires_at > now &&
    authorization?.consumed_at === null;
  let plan = {};
  try { plan = JSON.parse(row.plan_json); } catch {}
  const mcpSubmitAuthorization = supportsMcpTrainingSubmit(plan);
  const ownerSelected = plan.execution_kind === "owner_selected_python";
  const admission = ownerSelected ? ownerTrainingAdmissionEnabled(env) : mapConfig.admission_enabled;
  const providerConfigured = isConfigured(env);
  const [budgetPolicy, gpuWorkloadAdmission] = state === "prepared"
    ? await Promise.all([readProviderBudgetPolicy(db), readModalGpuWorkloadAdmission(db, env)])
    : [null, null];
  const monthlyLimit = ownerSelected ? plan.monthly_budget_microusd : mapConfig.monthly_microusd;
  const budgetAssessment = budgetPolicy ? assessModalTrainingBudget(budgetPolicy, {
    maxCostMicrousd: plan.max_cost_microusd, monthlyLimitMicrousd: monthlyLimit,
    requireRemaining: true,
  }) : null;
  const modalPolicyReady = budgetAssessment?.policyAvailable === true;
  const gpuAdmissionReady = gpuWorkloadAdmission?.enabled === true;
  const budgetWithinPolicy = budgetAssessment?.limitsSatisfied === true;
  const submitAdmissionReady = admission && gpuAdmissionReady && budgetWithinPolicy;
  const readinessBlocker = state !== "prepared" ? null
    : !modalPolicyReady ? "PROVIDER_BUDGET_POLICY_UNAVAILABLE"
    : !gpuWorkloadAdmission?.available ? "MODAL_GPU_WORKLOAD_ADMISSION_POLICY_UNAVAILABLE"
    : !gpuAdmissionReady ? "MODAL_GPU_WORKLOAD_ADMISSION_DISABLED"
    : !budgetWithinPolicy ? "TRAINING_BUDGET_EXCEEDS_MODAL_PROVIDER_POLICY"
    : !admission ? (ownerSelected ? "OWNER_TRAINING_ADMISSION_DISABLED" : "MAP_TRAINING_ADMISSION_DISABLED")
    : !providerConfigured ? "TRAINING_PROVIDER_ADAPTER_NOT_CONFIGURED" : null;
  const nextAllowedActions = providerResult && row.cleanup_confirmed_at !== null
    ? [...(providerResult.state === "succeeded" ? ["training_checkpoint",
      ...(Array.isArray(providerResult.artifacts) && providerResult.artifacts.length ? ["training_artifact"] : [])]
      : providerResult.failure_code === "TRAINING_RUNTIME_LIMIT" ? ["training_checkpoint"] : [])]
    : state === "cleanup_pending" ? ["training_status"]
    : state === "cancel_requested" ? ["training_status"]
    : TRAINING_CANCELLABLE_STATES.includes(state) ? ["training_status", "training_cancel"]
    : state === "prepared" ? [...(submitAdmissionReady && providerConfigured && (authorized || mcpSubmitAuthorization) ? ["training_submit"] : []), "training_cancel"] : [];
  return { schema_version: 2, status: "ok",
    human_summary: readinessBlocker === "OWNER_TRAINING_ADMISSION_DISABLED"
      ? "保存済み計画は確認できましたが、owner-selected GPUの受付は停止中です。"
      : readinessBlocker === "MODAL_GPU_WORKLOAD_ADMISSION_DISABLED"
      ? "Modal GPUの共通受付ポリシーが停止中です。"
      : readinessBlocker === "MODAL_GPU_WORKLOAD_ADMISSION_POLICY_UNAVAILABLE"
      ? "Modal GPU workload受付ポリシーを確認できません。"
      : readinessBlocker === "PROVIDER_BUDGET_POLICY_UNAVAILABLE"
      ? "Modal計算ルート共通の予算ポリシーを確認できません。"
      : readinessBlocker === "TRAINING_PROVIDER_ADAPTER_NOT_CONFIGURED"
      ? "保存済み計画は確認できましたが、実行アダプターが設定されていません。"
      : row.dispatch_rejection === "TRAINING_ADMISSION_DISABLED"
      ? "学習プロバイダーの受付が停止されたため、実行されませんでした。"
      : row.dispatch_rejection === "TRAINING_AUTHORIZATION_EXPIRED"
      ? "実行確認の有効期限が切れたため、実行されませんでした。"
      : "保存済みの学習計画の状態です。",
    machine_state: { run_id: runId, state, execution_kind: plan.execution_kind || "map_training",
      plan_fingerprint: row.fingerprint,
      expires_at: row.expires_at, cancelled_at: row.cancelled_at,
      cleanup_state: outcome.cleanup_state,
      ...(outcome.execution_state ? { execution_state: outcome.execution_state } : {}),
      ...(providerResult && row.cleanup_confirmed_at !== null ? providerResult : {}),
      authorization_state: state !== "prepared" ? "none" : !submitAdmissionReady ? "unavailable" : authorized ? "authorized" : "required",
      ...(!mcpSubmitAuthorization && submitAdmissionReady && providerConfigured && !authorized && state === "prepared"
        ? { authorization_url: trainingAuthorizationUrl(runId, row.fingerprint) } : {}),
      ...(row.dispatch_rejection ? { reason: row.dispatch_rejection } : {}) },
    next_allowed_actions: nextAllowedActions,
    blocking_reason: readinessBlocker || row.dispatch_rejection || null };
}

export async function loadApprovedTrainingPlan(db, owner, runId, fingerprint) {
  const row = await db.prepare(`SELECT plan_json, fingerprint, dispatch_claimed_at
    FROM training_plans WHERE owner_id=? AND id=?`).bind(owner, runId).first();
  if (!row || row.fingerprint !== fingerprint || row.dispatch_claimed_at === null) {
    throw new Error("RUN_NOT_FOUND");
  }
  let plan;
  try { plan = JSON.parse(row.plan_json); } catch { throw new Error("TRAINING_PLAN_INVALID"); }
  if (!plan || typeof plan !== "object" || Array.isArray(plan)) throw new Error("TRAINING_PLAN_INVALID");
  return { ...plan, run_id: runId };
}

const PERSISTED_PROVIDER_RESULT_FIELDS = ["state", "execution_kind", "exit_code", "gpu_used", "gpu", "checkpoint", "metrics",
  "artifacts", "cleanup", "failure_code", "output", "output_truncated", "steps", "dataset", "run_name",
  "source_sha", "image_digest", "cleanup_state"];
function validDigest(value) {
  return typeof value === "string" && /^[a-f0-9]{64}$/.test(value);
}

function validCheckpoint(value) {
  return value && typeof value === "object" && !Array.isArray(value) &&
    value.filename === "checkpoint.pt" && Number.isInteger(value.size_bytes) &&
    value.size_bytes > 0 && value.size_bytes <= 1024 ** 3 && validDigest(value.sha256);
}

function validMapCheckpoint(value) {
  return value && typeof value === "object" && !Array.isArray(value) &&
    /^step-[0-9]{9}-[a-f0-9]{8}\.pt$/.test(value.filename || "") &&
    Number.isInteger(value.size_bytes) && value.size_bytes > 0 && value.size_bytes <= 1024 ** 3 &&
    validDigest(value.sha256);
}

function validMetrics(value) {
  return value && typeof value === "object" && !Array.isArray(value) &&
    value.filename === "metrics.json" && Number.isInteger(value.size_bytes) &&
    value.size_bytes > 0 && value.size_bytes <= 8192 && validDigest(value.sha256) &&
    value.values && typeof value.values === "object" && !Array.isArray(value.values) &&
    Object.keys(value.values).length > 0 && Object.keys(value.values).length <= 64;
}

async function validArtifacts(value) {
  if (!Array.isArray(value) || value.length > 14) return false;
  for (const item of value) {
    if (!item || typeof item !== "object" || Array.isArray(item) ||
        typeof item.path !== "string" || !item.path.startsWith("artifacts/") ||
        item.path.split("/").some((part) => !part || part === "." || part === ".." ||
          !/^[A-Za-z0-9_.-]+$/.test(part)) ||
        typeof item.artifact_id !== "string" || !validDigest(item.artifact_id) ||
        !Number.isInteger(item.size_bytes) || item.size_bytes < 1 || item.size_bytes > 256 * 1024 * 1024 ||
        !validDigest(item.sha256)) return false;
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(item.path));
    const artifactId = encodeHex(new Uint8Array(digest));
    if (item.artifact_id !== artifactId) return false;
  }
  return true;
}

export async function persistTrainingTerminalResult(db, owner, runId, fingerprint, result, now) {
  const requestedCleanup = result?.cleanup_state || result?.cleanup || "unknown";
  if (!result || !isTerminalTrainingState(result.state) ||
      !Object.hasOwn(TRAINING_CLEANUP_ORDER, requestedCleanup)) return false;
  const mapTraining = result.execution_kind === "map_training";
  if (result.exit_code !== undefined && result.exit_code !== null &&
      (!Number.isInteger(result.exit_code) || result.exit_code < 0 || result.exit_code > 255)) return false;
  if (result.gpu_used !== undefined && typeof result.gpu_used !== "boolean") return false;
  if (result.failure_code !== undefined && result.failure_code !== null &&
      (typeof result.failure_code !== "string" || result.failure_code.length > 128)) return false;
  if (result.output !== undefined && typeof result.output !== "string") return false;
  if (result.output_truncated !== undefined && typeof result.output_truncated !== "boolean") return false;
  if (result.artifacts !== undefined && !await validArtifacts(result.artifacts)) return false;
  if (result.state === "succeeded" && (result.gpu_used !== true ||
      (mapTraining
        ? (typeof result.steps !== "number" || !Number.isInteger(result.steps) || result.steps < 1 ||
          result.steps > 10_000_000 || !validMapCheckpoint(result.checkpoint) ||
          result.metrics !== undefined || (result.artifacts !== undefined && !await validArtifacts(result.artifacts)))
        : (result.exit_code !== 0 || !validCheckpoint(result.checkpoint) || !validMetrics(result.metrics) ||
          !await validArtifacts(result.artifacts))))) return false;
  const bounded = Object.fromEntries(PERSISTED_PROVIDER_RESULT_FIELDS
    .filter((key) => Object.hasOwn(result, key)).map((key) => [key, result[key]]));
  if (requestedCleanup === "confirmed") {
    delete bounded.cleanup_state;
    bounded.cleanup = "confirmed";
  } else {
    delete bounded.cleanup;
    bounded.cleanup_state = requestedCleanup;
  }
  if (typeof bounded.output === "string" && new TextEncoder().encode(bounded.output).byteLength > 8192) return false;
  if (Object.hasOwn(bounded, "gpu") && bounded.gpu !== null) {
    const gpu = bounded.gpu;
    if (!gpu || typeof gpu !== "object" || Array.isArray(gpu) ||
        typeof gpu.name !== "string" || gpu.name.length > 256 ||
        !Array.isArray(gpu.capability) || gpu.capability.length !== 2 ||
        gpu.capability.some((part) => !Number.isInteger(part) || part < 0 || part > 100) ||
        gpu.cuda !== null && (typeof gpu.cuda !== "string" || gpu.cuda.length > 32)) return false;
    bounded.gpu = { name: gpu.name, capability: gpu.capability, cuda: gpu.cuda ?? null };
  }
  let json;
  try { json = JSON.stringify(bounded); } catch { return false; }
  if (typeof json !== "string" || new TextEncoder().encode(json).byteLength > 65536) return false;
  const current = await db.prepare(`SELECT provider_observation_json, provider_result_json, cleanup_confirmed_at
    FROM training_plans WHERE owner_id=? AND id=? AND fingerprint=? AND dispatch_claimed_at IS NOT NULL`)
    .bind(owner, runId, fingerprint).first();
  if (!current) return false;
  let previous = null;
  try { previous = JSON.parse(current.provider_observation_json); } catch {}
  if (current.provider_observation_json !== null && !isKnownTrainingObservation(previous)) return false;
  if (previous && isTerminalTrainingState(previous.state) && previous.state !== result.state) return false;
  const previousCleanup = previous?.cleanup_state || previous?.cleanup || "unknown";
  const cleanup = TRAINING_CLEANUP_ORDER[previousCleanup] > TRAINING_CLEANUP_ORDER[requestedCleanup]
    ? previousCleanup : requestedCleanup;
  if (current.cleanup_confirmed_at !== null && cleanup !== "confirmed") return false;
  if (cleanup !== requestedCleanup) {
    delete bounded.cleanup;
    delete bounded.cleanup_state;
    if (cleanup === "confirmed") bounded.cleanup = "confirmed";
    else bounded.cleanup_state = cleanup;
    try { json = JSON.stringify(bounded); } catch { return false; }
    if (typeof json !== "string" || new TextEncoder().encode(json).byteLength > 65536) return false;
  }
  const saved = cleanup === "confirmed"
    ? await db.prepare(`UPDATE training_plans SET
        provider_observation_json=?,
        provider_result_json=COALESCE(provider_result_json, ?),
        cleanup_confirmed_at=COALESCE(cleanup_confirmed_at, ?)
      WHERE owner_id=? AND id=? AND fingerprint=? AND dispatch_claimed_at IS NOT NULL
        AND provider_observation_json IS ? AND (provider_result_json IS NULL OR provider_result_json=?)`)
      .bind(json, json, now, owner, runId, fingerprint, current.provider_observation_json ?? null, json).run()
    : await db.prepare(`UPDATE training_plans SET provider_observation_json=?
      WHERE owner_id=? AND id=? AND fingerprint=? AND dispatch_claimed_at IS NOT NULL
        AND provider_result_json IS NULL
        AND provider_observation_json IS ?`)
      .bind(json, owner, runId, fingerprint, current.provider_observation_json ?? null).run();
  return (saved?.meta?.changes ?? saved?.changes ?? 0) > 0;
}

export async function persistTrainingObservation(db, owner, runId, fingerprint, observation, now) {
  if (!observation || !TRAINING_OBSERVATION_STATES.includes(observation.state)) return false;
  const cleanup = observation.cleanup_state || observation.cleanup || "unknown";
  if (!Object.hasOwn(TRAINING_CLEANUP_ORDER, cleanup) || cleanup === "confirmed") return false;
  const bounded = { state: observation.state, cleanup_state: cleanup };
  if (observation.failure_code !== undefined && observation.failure_code !== null) {
    if (typeof observation.failure_code !== "string" || observation.failure_code.length > 128) return false;
    bounded.failure_code = observation.failure_code;
  }
  let json;
  try { json = JSON.stringify(bounded); } catch { return false; }
  const current = await db.prepare(`SELECT provider_observation_json FROM training_plans
    WHERE owner_id=? AND id=? AND fingerprint=? AND dispatch_claimed_at IS NOT NULL`)
    .bind(owner, runId, fingerprint).first();
  if (!current) return false;
  if (current.provider_observation_json === json) return true;
  let previous = null;
  try { previous = JSON.parse(current.provider_observation_json); } catch {}
  if (current.provider_observation_json !== null && !isKnownTrainingObservation(previous)) return false;
  if (previous && !canAdvanceTrainingObservation(previous, bounded)) return false;
  const saved = await db.prepare(`UPDATE training_plans SET provider_observation_json=?
    WHERE owner_id=? AND id=? AND fingerprint=? AND dispatch_claimed_at IS NOT NULL
      AND provider_observation_json IS ?`)
    .bind(json, owner, runId, fingerprint, current.provider_observation_json ?? null).run();
  return (saved?.meta?.changes ?? saved?.changes ?? 0) > 0;
}

function isKnownTrainingObservation(value) {
  const state = value?.state;
  const cleanup = value?.cleanup_state || value?.cleanup || "unknown";
  return (isTerminalTrainingState(state) || Object.hasOwn(TRAINING_OBSERVATION_ORDER, state)) &&
    Object.hasOwn(TRAINING_CLEANUP_ORDER, cleanup);
}

function canAdvanceTrainingObservation(previous, next) {
  const previousStateOrder = TRAINING_OBSERVATION_ORDER[previous?.state];
  const nextStateOrder = TRAINING_OBSERVATION_ORDER[next?.state];
  const previousCleanupOrder = TRAINING_CLEANUP_ORDER[previous?.cleanup_state || previous?.cleanup || "unknown"];
  const nextCleanupOrder = TRAINING_CLEANUP_ORDER[next?.cleanup_state || next?.cleanup || "unknown"];
  return Number.isInteger(previousStateOrder) && Number.isInteger(nextStateOrder) &&
    Number.isInteger(previousCleanupOrder) && Number.isInteger(nextCleanupOrder) &&
    nextStateOrder >= previousStateOrder && nextCleanupOrder >= previousCleanupOrder;
}
