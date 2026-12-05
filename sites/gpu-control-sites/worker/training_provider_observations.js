import { TRAINING_CLEANUP_ORDER, TRAINING_OBSERVATION_ORDER, TRAINING_OBSERVATION_STATES,
  TRAINING_TERMINAL_STATES }
  from "./provider_lifecycle_contract.js";
import { encodeHex, lowercaseHexFragment, lowercaseHexPattern } from "./hex.js";
import { trainingCleanupState } from "./training_cleanup_state.js";
import { parseJsonTextOrNull } from "./json_codec.js";

const TERMINAL_TRAINING_STATES = new Set(TRAINING_TERMINAL_STATES);
const LOWERCASE_HEX_64 = new RegExp(lowercaseHexPattern(32));
const MAP_CHECKPOINT_FILENAME = new RegExp(
  `^step-[0-9]{9}-${lowercaseHexFragment(4)}\\.pt(?![\\s\\S])`,
);

const PERSISTED_PROVIDER_RESULT_FIELDS = ["state", "execution_kind", "exit_code", "gpu_used", "gpu", "checkpoint", "metrics",
  "artifacts", "failure_code", "output", "output_truncated", "steps", "dataset", "run_name",
  "source_sha", "image_digest", "cleanup_state"];
function validDigest(value) {
  return typeof value === "string" && LOWERCASE_HEX_64.test(value);
}

function validCheckpoint(value) {
  return value && typeof value === "object" && !Array.isArray(value) &&
    value.filename === "checkpoint.pt" && Number.isInteger(value.size_bytes) &&
    value.size_bytes > 0 && value.size_bytes <= 1024 ** 3 && validDigest(value.sha256);
}

function validMapCheckpoint(value) {
  return value && typeof value === "object" && !Array.isArray(value) &&
    MAP_CHECKPOINT_FILENAME.test(value.filename || "") &&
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
  const requestedCleanup = trainingCleanupState(result);
  if (!result || !TERMINAL_TRAINING_STATES.has(result.state) ||
      requestedCleanup === null) return false;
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
  // cleanup_state is the persisted contract. Accept the adapter's historical
  // `cleanup` alias only at this boundary, then store one canonical field.
  delete bounded.cleanup;
  bounded.cleanup_state = requestedCleanup;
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
  const previous = parseJsonTextOrNull(current.provider_observation_json);
  if (current.provider_observation_json !== null && !isKnownTrainingObservation(previous)) return false;
  if (previous && TERMINAL_TRAINING_STATES.has(previous.state) && previous.state !== result.state) return false;
  const previousCleanup = trainingCleanupState(previous);
  if (previous && previousCleanup === null) return false;
  const cleanup = TRAINING_CLEANUP_ORDER[previousCleanup] > TRAINING_CLEANUP_ORDER[requestedCleanup]
    ? previousCleanup : requestedCleanup;
  if (current.cleanup_confirmed_at !== null && cleanup !== "confirmed") return false;
  if (cleanup !== requestedCleanup) {
    bounded.cleanup_state = cleanup;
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
  const cleanup = trainingCleanupState(observation);
  if (cleanup === null || cleanup === "confirmed") return false;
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
  const previous = parseJsonTextOrNull(current.provider_observation_json);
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
  const cleanup = trainingCleanupState(value);
  return (TERMINAL_TRAINING_STATES.has(state) || Object.hasOwn(TRAINING_OBSERVATION_ORDER, state)) &&
    cleanup !== null;
}

function canAdvanceTrainingObservation(previous, next) {
  const previousStateOrder = TRAINING_OBSERVATION_ORDER[previous?.state];
  const nextStateOrder = TRAINING_OBSERVATION_ORDER[next?.state];
  const previousCleanup = trainingCleanupState(previous);
  const nextCleanup = trainingCleanupState(next);
  if (previousCleanup === null || nextCleanup === null) return false;
  const previousCleanupOrder = TRAINING_CLEANUP_ORDER[previousCleanup];
  const nextCleanupOrder = TRAINING_CLEANUP_ORDER[nextCleanup];
  return Number.isInteger(previousStateOrder) && Number.isInteger(nextStateOrder) &&
    Number.isInteger(previousCleanupOrder) && Number.isInteger(nextCleanupOrder) &&
    nextStateOrder >= previousStateOrder && nextCleanupOrder >= previousCleanupOrder;
}
