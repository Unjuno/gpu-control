import { canonicalJson } from "./canonical_json.js";
import { WORKLOADS } from "./workload_registry.js";
import { GOOGLE_COLAB_WORKLOAD } from "./retired_colab_history.js";
import { PUBLIC_CLEANUP_STATES, PUBLIC_RUN_STATES, PUBLIC_TERMINAL_STATES, PROVIDER_ADAPTER_RUN_STATES,
  PROVIDER_CLEANUP_ORDER, PROVIDER_STATE_ORDER }
  from "./provider_lifecycle_contract.js";

const DELEGATED_WORKLOADS = [WORKLOADS.kaggle_training.id,
  WORKLOADS.huggingface_evaluation.id, WORKLOADS.modal_gpu_canary.id, GOOGLE_COLAB_WORKLOAD];

export async function readDelegatedPlan(env, owner, runId) {
  try {
    const row = await env.DB.prepare(`SELECT id, fingerprint, workload, approved_plan_json, state, created_at, expires_at,
        provider_handle_json, provider_state, provider_response_json, updated_at, cancelled_at, terminal_at,
        source_run_id, submit_attempted_at, zero_gpu_request_id, zero_gpu_capability_sha256,
        zero_gpu_capability_expires_at, zero_gpu_receipt_sha256, zero_gpu_receipt_json,
        zero_gpu_receipt_received_at
      FROM gateway_delegated_plans WHERE owner_id=? AND id=?`).bind(owner, runId).first();
    return row && DELEGATED_WORKLOADS.includes(row.workload) &&
      typeof row.approved_plan_json === "string" ? row : null;
  } catch {
    return null;
  }
}

function boundedProviderHandle(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const encoded = canonicalJson(value);
  return new TextEncoder().encode(encoded).byteLength <= 16 * 1024 ? encoded : null;
}

export async function persistProviderAdapterRunResponse(env, owner, runId, response) {
  const sourceMachine = response?.machine_state;
  if (!sourceMachine || typeof sourceMachine !== "object" || Array.isArray(sourceMachine)) return response;
  const machine = sourceMachine.state === "claimed" ? { ...sourceMachine, state: "queued" } : sourceMachine;
  const normalizedResponse = machine === sourceMachine ? response : { ...response, machine_state: machine };
  if (machine.state !== undefined &&
      (typeof machine.state !== "string" || !PROVIDER_ADAPTER_RUN_STATES.includes(machine.state) || machine.run_id !== runId)) {
    throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
  }
  if (machine.cleanup_state !== undefined &&
      (typeof machine.cleanup_state !== "string" || !PUBLIC_CLEANUP_STATES.includes(machine.cleanup_state))) {
    throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
  }
  const result = machine.result;
  if (result !== undefined && result !== null &&
      (typeof result !== "object" || Array.isArray(result))) {
    throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
  }
  if (result && typeof result === "object" && !Array.isArray(result)) {
    if ((result.run_id !== undefined && result.run_id !== runId) ||
        (result.cleanup_state !== undefined &&
          (typeof result.cleanup_state !== "string" || !PUBLIC_CLEANUP_STATES.includes(result.cleanup_state)))) {
      throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
    }
  }
  const handleJson = machine.provider_handle === undefined ? null : boundedProviderHandle(machine.provider_handle);
  if (machine.provider_handle !== undefined &&
      (handleJson === null || machine.provider_handle.run_id !== runId)) {
    throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
  }
  const state = machine.state ?? null;
  const responseJson = canonicalJson(normalizedResponse);
  if (new TextEncoder().encode(responseJson).byteLength > 64 * 1024) {
    throw new Error("GATEWAY_DELEGATION_RESPONSE_TOO_LARGE");
  }
  for (let attempt = 0; attempt < 4; attempt++) {
    const row = await readDelegatedPlan(env, owner, runId);
    if (!row) throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
    const savedResponse = readStoredResponse(row.provider_response_json);
    const currentResponse = savedResponse && typeof savedResponse === "object" && !Array.isArray(savedResponse)
      ? savedResponse : persistedStateEnvelope(runId, row.provider_state);
    const chosen = chooseProviderObservation(currentResponse, normalizedResponse, row.provider_state, state);
    if (chosen === currentResponse) return currentResponse;
    const storedState = chosen?.machine_state?.state ?? row.provider_state ?? null;
    const chosenHandle = chosen?.machine_state?.provider_handle;
    const chosenHandleJson = chosenHandle === undefined ? null : boundedProviderHandle(chosenHandle);
    const storedResponse = canonicalJson(chosen);
    if (new TextEncoder().encode(storedResponse).byteLength > 64 * 1024) {
      throw new Error("GATEWAY_DELEGATION_RESPONSE_TOO_LARGE");
    }
    const updated = await env.DB.prepare(`UPDATE gateway_delegated_plans
      SET provider_handle_json=COALESCE(?, provider_handle_json), provider_state=?,
        provider_response_json=?, updated_at=?
      WHERE owner_id=? AND id=? AND provider_state IS ? AND provider_response_json IS ?`)
      .bind(chosenHandleJson, storedState, storedResponse, Math.floor(Date.now() / 1000), owner, runId,
        row.provider_state, row.provider_response_json).run();
    if (updated?.meta?.changes === 1) return chosen;
  }
  const latest = await readDelegatedPlan(env, owner, runId);
  if (!latest) throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
  const savedResponse = readStoredResponse(latest.provider_response_json);
  const latestResponse = savedResponse && typeof savedResponse === "object" && !Array.isArray(savedResponse)
    ? savedResponse : persistedStateEnvelope(runId, latest.provider_state);
  if (!latestResponse) throw new Error("GATEWAY_DELEGATION_OBSERVATION_CONFLICT");
  return latestResponse;
}

function readStoredResponse(value) {
  if (typeof value !== "string" || value.length > 64 * 1024) return null;
  try { return JSON.parse(value); } catch { return null; }
}

function persistedStateEnvelope(runId, state) {
  if (!state || !PUBLIC_RUN_STATES.includes(state)) return null;
  const terminal = PUBLIC_TERMINAL_STATES.includes(state);
  return { schema_version: 2, status: terminal ? "ok" : "pending",
    human_summary: "以前のprovider応答は保存されていないため、永続化された状態のみを返しました。",
    machine_state: { run_id: runId, state }, next_allowed_actions: ["experiment_status"],
    blocking_reason: null };
}

function chooseProviderObservation(current, incoming, persistedState, incomingState) {
  if (!current || typeof current !== "object" || Array.isArray(current)) return incoming;
  const currentState = persistedState || current.machine_state?.state || null;
  if (!currentState) return incoming;
  if (!incomingState) return mergeProviderHandle(current, current, incoming);
  const currentRank = PROVIDER_STATE_ORDER[currentState] ?? 0;
  const incomingRank = PROVIDER_STATE_ORDER[incomingState] ?? 0;
  if (incomingRank < currentRank) return mergeProviderHandle(current, current, incoming);
  if (incomingRank > currentRank) return mergeProviderResult(current, incoming);
  if (currentRank < PROVIDER_STATE_ORDER.succeeded) {
    return cleanupOrder(incoming) < cleanupOrder(current)
      ? mergeProviderHandle(current, current, incoming) : mergeProviderResult(current, incoming);
  }
  if (incomingState !== currentState) return mergeProviderHandle(current, current, incoming);
  const currentCleanup = cleanupOrder(current);
  const incomingCleanup = cleanupOrder(incoming);
  if (incomingCleanup < currentCleanup) return mergeProviderHandle(current, current, incoming);
  if (incomingCleanup > currentCleanup) return mergeProviderResult(current, incoming, true);
  return mergeProviderResult(current, incoming, true);
}

function cleanupOrder(response) {
  const cleanup = cleanupState(response);
  return PROVIDER_CLEANUP_ORDER[cleanup] ?? 0;
}

function cleanupState(response) {
  const machine = response?.machine_state;
  return machine?.cleanup_state || machine?.result?.cleanup_state ||
    response?.result?.cleanup_state || (response?.cleanup_confirmed === true ? "confirmed" : "unknown");
}

function mergeProviderResult(current, incoming, preferCurrent = false) {
  const currentResult = current?.result || current?.machine_state?.result;
  const incomingResult = incoming?.result || incoming?.machine_state?.result;
  let merged = incoming;
  if (currentResult && !incomingResult) {
    merged = current?.result
      ? { ...incoming, result: currentResult }
      : { ...incoming, machine_state: { ...incoming.machine_state, result: currentResult } };
  } else if (currentResult && incomingResult) {
    const result = preferCurrent
      ? { ...incomingResult, ...currentResult,
        ...(incomingResult.cleanup_state ? { cleanup_state: incomingResult.cleanup_state } : {}) }
      : { ...currentResult, ...incomingResult };
    merged = incoming?.result || current?.result
      ? { ...incoming, result }
      : { ...incoming, machine_state: { ...incoming.machine_state, result } };
  }
  return preserveCurrentCleanup(mergeProviderHandle(merged, current, incoming), current, incoming);
}

function preserveCurrentCleanup(response, current, incoming) {
  const currentCleanup = cleanupState(current);
  const incomingCleanup = cleanupState(incoming);
  if (currentCleanup === incomingCleanup ||
      cleanupOrder(current) < cleanupOrder(incoming)) return response;
  const next = { ...response };
  if (next.machine_state && typeof next.machine_state === "object" && !Array.isArray(next.machine_state)) {
    const machine = { ...next.machine_state, cleanup_state: currentCleanup };
    if (machine.result && typeof machine.result === "object" && !Array.isArray(machine.result)) {
      machine.result = { ...machine.result, cleanup_state: currentCleanup };
    }
    next.machine_state = machine;
  }
  if (next.result && typeof next.result === "object" && !Array.isArray(next.result)) {
    next.result = { ...next.result, cleanup_state: currentCleanup };
  }
  if (Object.hasOwn(next, "cleanup_confirmed")) next.cleanup_confirmed = currentCleanup === "confirmed";
  return next;
}

function mergeProviderHandle(response, current, incoming) {
  const currentHandle = current?.machine_state?.provider_handle;
  const incomingHandle = incoming?.machine_state?.provider_handle;
  const incomingIsMoreSpecific = incomingHandle &&
    (!currentHandle || currentHandle.transport === "modal_spawn_v1" && incomingHandle.transport !== "modal_spawn_v1");
  const handle = incomingIsMoreSpecific ? incomingHandle : currentHandle;
  if (!handle || response?.machine_state?.provider_handle === handle) return response;
  return { ...response, machine_state: { ...response.machine_state, provider_handle: handle } };
}

export function publicProviderAdapterResponse(response) {
  const sourceMachine = response?.machine_state;
  if (!sourceMachine || typeof sourceMachine !== "object" || Array.isArray(sourceMachine)) {
    return response;
  }
  const { provider_handle: _privateHandle, ...publicMachineState } = sourceMachine;
  if (publicMachineState.state === "claimed") publicMachineState.state = "queued";
  if (sourceMachine.provider_handle === undefined && publicMachineState.state === sourceMachine.state) return response;
  return { ...response, machine_state: publicMachineState };
}
