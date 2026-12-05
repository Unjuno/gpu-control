import { isMcpResultEnvelope } from "./mcp_result_envelope.js";
import {
  PROVIDER_ADAPTER_CAPABILITY_PROVIDER_FIELDS,
  PROVIDER_ADAPTER_CAPABILITY_STATE_FIELDS,
} from "./provider_adapter_capabilities_contract.js";
import { PROVIDERS, PROVIDER_ROUTES } from "./provider_catalog.js";
import { isOwnerTrainingReadiness } from "./owner_training_readiness.js";
import { WORKLOADS } from "./workload_registry.js";

const STATE_FIELDS = [...PROVIDER_ADAPTER_CAPABILITY_STATE_FIELDS].sort();
const PROVIDER_FIELDS = [...PROVIDER_ADAPTER_CAPABILITY_PROVIDER_FIELDS].sort();
const ADAPTER_WORKLOADS = Object.values(WORKLOADS).filter((workload) =>
  workload.adapter_manifest && PROVIDER_ROUTES[workload.provider]?.adapter_hosted);
const EXPECTED_WORKLOAD_IDS = ADAPTER_WORKLOADS.map((workload) => workload.id);
const EXPECTED_PROVIDERS = [];
for (const workload of ADAPTER_WORKLOADS) {
  const routeId = workload.provider;
  if (EXPECTED_PROVIDERS.some((provider) => provider.id === routeId)) continue;
  const provider = PROVIDERS[PROVIDER_ROUTES[routeId].provider];
  EXPECTED_PROVIDERS.push({ id: routeId,
    paid_fallback: provider?.paid_fallback_allowed === true });
}

/** Validate the adapter-owned capabilities projection before Sites uses any route evidence. */
export function isProviderAdapterCapabilities(value) {
  if (!isMcpResultEnvelope(value) || value.status !== "ok") return false;
  const state = value.machine_state;
  if (Object.keys(state).sort().join(",") !== STATE_FIELDS.join(",") ||
      !Array.isArray(state.workloads) ||
      state.workloads.length !== EXPECTED_WORKLOAD_IDS.length ||
      state.workloads.some((id, index) => id !== EXPECTED_WORKLOAD_IDS[index]) ||
      !Array.isArray(state.providers) ||
      state.providers.length !== EXPECTED_PROVIDERS.length ||
      !isOwnerTrainingReadiness(state.owner_selected_training)) return false;
  return state.providers.every((provider, index) => {
    const expected = EXPECTED_PROVIDERS[index];
    return provider && typeof provider === "object" && !Array.isArray(provider) &&
      Object.keys(provider).sort().join(",") === PROVIDER_FIELDS.join(",") &&
      provider.id === expected.id && typeof provider.configured === "boolean" &&
      provider.paid_fallback === expected.paid_fallback;
  });
}
