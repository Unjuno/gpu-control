import { canonicalJson } from "./canonical_json.js";
import { WORKLOADS } from "./workload_registry.js";
import { GOOGLE_COLAB_WORKLOAD } from "./google_colab_plan.js";
import { PUBLIC_CLEANUP_STATES, PUBLIC_RUN_STATES } from "./provider_lifecycle_contract.js";

const DELEGATED_WORKLOADS = [WORKLOADS.kaggle_training.id,
  WORKLOADS.huggingface_evaluation.id, WORKLOADS.modal_gpu_canary.id, GOOGLE_COLAB_WORKLOAD];

export async function readDelegatedPlan(env, owner, runId) {
  try {
    const row = await env.DB.prepare(`SELECT id, fingerprint, workload, approved_plan_json, state, created_at, expires_at,
        provider_handle_json, provider_state, provider_response_json, updated_at, cancelled_at, terminal_at,
        source_run_id, submit_attempted_at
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

export async function persistProviderAdapterObservation(env, owner, runId, response) {
  const sourceMachine = response?.machine_state;
  if (!sourceMachine || typeof sourceMachine !== "object" || Array.isArray(sourceMachine)) return;
  const machine = sourceMachine.state === "claimed"
    ? { ...sourceMachine, state: "queued" }
    : sourceMachine;
  const normalizedResponse = machine === sourceMachine
    ? response
    : { ...response, machine_state: machine };
  const state = machine.state;
  if (state !== undefined &&
      (typeof state !== "string" || !PUBLIC_RUN_STATES.includes(state) || machine.run_id !== runId)) {
    throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
  }
  if (machine.cleanup_state !== undefined &&
      (typeof machine.cleanup_state !== "string" || !PUBLIC_CLEANUP_STATES.includes(machine.cleanup_state))) {
    throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
  }
  const result = machine.result;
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
  const persistedState = state ?? null;
  const responseJson = canonicalJson(normalizedResponse);
  if (new TextEncoder().encode(responseJson).byteLength > 64 * 1024) {
    throw new Error("GATEWAY_DELEGATION_RESPONSE_TOO_LARGE");
  }
  const now = Math.floor(Date.now() / 1000);
  await env.DB.prepare(`UPDATE gateway_delegated_plans
    SET provider_handle_json=COALESCE(?, provider_handle_json), provider_state=COALESCE(?, provider_state),
      provider_response_json=?, updated_at=? WHERE owner_id=? AND id=?`)
    .bind(handleJson, persistedState, responseJson, now, owner, runId).run();
}

export function publicProviderAdapterResponse(response) {
  const sourceMachine = response?.machine_state;
  if (!sourceMachine || typeof sourceMachine !== "object" || Array.isArray(sourceMachine)) {
    return response;
  }
  const { provider_handle: _privateHandle, ...publicMachineState } = sourceMachine;
  if (publicMachineState.state === "claimed") publicMachineState.state = "queued";
  if (sourceMachine.provider_handle === undefined && publicMachineState.state === sourceMachine.state) {
    return response;
  }
  return { ...response, machine_state: publicMachineState };
}
