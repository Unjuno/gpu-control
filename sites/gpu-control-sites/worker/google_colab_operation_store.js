import { canonicalJson } from "./canonical_json.js";
import { isValidOwnerId } from "./owner_identity.js";
import { lowercaseHexDigitsFragment } from "./hex.js";
import { isLowercaseHex } from "./hex.js";
import { GOOGLE_COLAB_EXECUTION_CLAIM_LEASE_SECONDS, GOOGLE_COLAB_MAX_RECEIPT_BYTES } from "./google_colab_execution_limits.js";

const STATES = new Set(["runtime_create_pending", "runtime_ready", "session_create_pending",
  "execution_pending", "execution_complete", "cleanup_pending", "terminal"]);
const TRANSITIONS = {
  runtime_create_pending: new Set(["runtime_ready", "cleanup_pending", "terminal"]),
  runtime_ready: new Set(["session_create_pending", "cleanup_pending"]),
  session_create_pending: new Set(["execution_pending", "cleanup_pending"]),
  execution_pending: new Set(["cleanup_pending"]),
  execution_complete: new Set(["execution_pending", "cleanup_pending"]),
  cleanup_pending: new Set(["cleanup_pending", "terminal"]),
  terminal: new Set(),
};
const UUID_V4_RE = new RegExp(`^${lowercaseHexDigitsFragment(8)}-${lowercaseHexDigitsFragment(4)}-4${lowercaseHexDigitsFragment(3)}-[89ab]${lowercaseHexDigitsFragment(3)}-${lowercaseHexDigitsFragment(12)}$`, "i");

function validIdentity(owner, runId, fingerprint) {
  return isValidOwnerId(owner) &&
    isLowercaseHex(runId || "", 16) && isLowercaseHex(fingerprint || "", 32);
}

function validUuid(value) {
  return typeof value === "string" && UUID_V4_RE.test(value);
}

/** Create the durable operation before the idempotent Google create_runtime call. */
export async function createGoogleColabOperation(db, { owner, runId, fingerprint, runtimeRequestId, now }) {
  if (!db || !validIdentity(owner, runId, fingerprint) || !validUuid(runtimeRequestId) || !Number.isSafeInteger(now)) {
    throw new Error("GOOGLE_COLAB_OPERATION_INVALID");
  }
  await db.prepare(`INSERT OR IGNORE INTO google_colab_run_operations
    (run_id, owner_id, plan_fingerprint, state, runtime_request_id, updated_at)
    SELECT p.id, p.owner_id, p.fingerprint, 'runtime_create_pending', ?, ?
    FROM gateway_delegated_plans p WHERE p.owner_id=? AND p.id=? AND p.fingerprint=?
      AND p.state='prepared' AND p.cancelled_at IS NULL AND p.expires_at>?`)
    .bind(runtimeRequestId, now, owner, runId, fingerprint, now).run();
  const row = await readGoogleColabOperation(db, owner, runId, fingerprint);
  if (!row || row.runtime_request_id !== runtimeRequestId) throw new Error("GOOGLE_COLAB_OPERATION_NOT_CREATED");
  return row;
}

/** Owner- and fingerprint-scoped operation read; never return another run's state. */
export async function readGoogleColabOperation(db, owner, runId, fingerprint) {
  if (!db || !validIdentity(owner, runId, fingerprint)) throw new Error("GOOGLE_COLAB_OPERATION_INVALID");
  return db.prepare(`SELECT run_id, owner_id, plan_fingerprint, state, runtime_request_id,
      execution_id, runtime_name, session_name, connection_ciphertext, connection_iv,
      execution_code_sha256, execution_result_json, execution_claimed_until, updated_at
    FROM google_colab_run_operations WHERE owner_id=? AND run_id=? AND plan_fingerprint=?`)
    .bind(owner, runId, fingerprint).first();
}

/** Claim the one allowed execute_code call; an expired claim is never replayed. */
export async function claimGoogleColabExecution(db, { owner, runId, fingerprint, now }) {
  if (!db || !validIdentity(owner, runId, fingerprint) || !Number.isSafeInteger(now) || now < 0 ||
      !Number.isSafeInteger(now + GOOGLE_COLAB_EXECUTION_CLAIM_LEASE_SECONDS)) {
    throw new Error("GOOGLE_COLAB_OPERATION_INVALID");
  }
  const claimedUntil = now + GOOGLE_COLAB_EXECUTION_CLAIM_LEASE_SECONDS;
  const update = await db.prepare(`UPDATE google_colab_run_operations SET execution_claimed_until=?, updated_at=?
    WHERE owner_id=? AND run_id=? AND plan_fingerprint=? AND state='execution_pending'
      AND execution_claimed_until IS NULL`)
    .bind(claimedUntil, now, owner, runId, fingerprint).run();
  if ((update?.meta?.changes ?? update?.changes ?? 0) === 1) return { claimed: true, claimedUntil };
  const current = await readGoogleColabOperation(db, owner, runId, fingerprint);
  return { claimed: false, claimedUntil: current?.execution_claimed_until ?? null };
}

/** Persist the one execution response only while the same caller still owns its lease. */
export async function completeGoogleColabExecution(db, {
  owner, runId, fingerprint, claimedUntil, result, now,
}) {
  if (!db || !validIdentity(owner, runId, fingerprint) || !Number.isSafeInteger(claimedUntil) ||
      claimedUntil < 0 || !Number.isSafeInteger(now) || now < 0 ||
      !result || typeof result !== "object" || Array.isArray(result)) {
    throw new Error("GOOGLE_COLAB_OPERATION_INVALID");
  }
  const encoded = canonicalJson(result);
  if (new TextEncoder().encode(encoded).byteLength > GOOGLE_COLAB_MAX_RECEIPT_BYTES) {
    throw new Error("GOOGLE_COLAB_OPERATION_RESULT_TOO_LARGE");
  }
  const update = await db.prepare(`UPDATE google_colab_run_operations
    SET state='execution_complete', execution_result_json=?, execution_claimed_until=NULL, updated_at=?
    WHERE owner_id=? AND run_id=? AND plan_fingerprint=? AND state='execution_pending'
      AND execution_claimed_until=? AND execution_claimed_until>=?`)
    .bind(encoded, now, owner, runId, fingerprint, claimedUntil, now).run();
  return (update?.meta?.changes ?? update?.changes ?? 0) === 1;
}

/** Compare-and-set one lifecycle step while preserving stable retry identities. */
export async function transitionGoogleColabOperation(db, input) {
  const { owner, runId, fingerprint, fromState, toState, now } = input || {};
  if (!db || !validIdentity(owner, runId, fingerprint) || !STATES.has(fromState) ||
      !TRANSITIONS[fromState]?.has(toState) || !Number.isSafeInteger(now)) {
    throw new Error("GOOGLE_COLAB_OPERATION_INVALID_TRANSITION");
  }
  const allowed = new Set(["execution_id", "runtime_name", "session_name", "connection_ciphertext",
    "connection_iv", "execution_code_sha256", "execution_result_json"]);
  const patch = input.patch || {};
  if (!patch || typeof patch !== "object" || Array.isArray(patch) || Object.keys(patch).some((key) => !allowed.has(key))) {
    throw new Error("GOOGLE_COLAB_OPERATION_INVALID");
  }
  if (patch.execution_id !== undefined && !validUuid(patch.execution_id)) throw new Error("GOOGLE_COLAB_OPERATION_INVALID");
  if (patch.runtime_name !== undefined && !/^runtimes\/[a-z][a-z0-9-]{0,62}$/.test(patch.runtime_name)) throw new Error("GOOGLE_COLAB_OPERATION_INVALID");
  if (patch.session_name !== undefined && !/^runtimes\/[a-z][a-z0-9-]{0,62}\/sessions\/[a-z][a-z0-9-]{0,62}$/.test(patch.session_name)) throw new Error("GOOGLE_COLAB_OPERATION_INVALID");
  if (patch.execution_code_sha256 !== undefined && !isLowercaseHex(patch.execution_code_sha256, 32)) throw new Error("GOOGLE_COLAB_OPERATION_INVALID");
  if (patch.execution_result_json !== undefined) {
    const encoded = canonicalJson(patch.execution_result_json);
    if (new TextEncoder().encode(encoded).byteLength > 64 * 1024) throw new Error("GOOGLE_COLAB_OPERATION_RESULT_TOO_LARGE");
    patch.execution_result_json = encoded;
  }
  if (toState === "execution_pending" &&
      (!validUuid(patch.execution_id) || !isLowercaseHex(patch.execution_code_sha256 || "", 32))) {
    throw new Error("GOOGLE_COLAB_OPERATION_INVALID");
  }
  const columns = Object.keys(patch);
  const clearExecutionClaim = fromState === "execution_pending" && toState !== "execution_pending";
  const assignments = ["state=?", "updated_at=?", ...(clearExecutionClaim ? ["execution_claimed_until=NULL"] : []),
    ...columns.map((column) => `${column}=?`)].join(", ");
  const bindings = [toState, now, ...columns.map((column) => patch[column]), owner, runId, fingerprint, fromState,
    patch.runtime_name ?? null, patch.session_name ?? null];
  const result = await db.prepare(`UPDATE google_colab_run_operations SET ${assignments}
    WHERE owner_id=? AND run_id=? AND plan_fingerprint=? AND state=?
      AND (runtime_name IS NULL OR runtime_name=COALESCE(?, runtime_name))
      AND (session_name IS NULL OR session_name=COALESCE(?, session_name))`).bind(...bindings).run();
  return (result?.meta?.changes ?? result?.changes ?? 0) === 1;
}
