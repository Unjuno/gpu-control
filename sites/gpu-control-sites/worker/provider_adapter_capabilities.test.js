import test from "node:test";
import assert from "node:assert/strict";
import { isProviderAdapterCapabilities } from "./provider_adapter_capabilities.js";
import { PROVIDERS, PROVIDER_ROUTES } from "./provider_catalog.js";
import { WORKLOADS } from "./workload_registry.js";

function capabilities() {
  const workloads = Object.values(WORKLOADS).filter((workload) =>
    workload.adapter_manifest && PROVIDER_ROUTES[workload.provider]?.adapter_hosted);
  const providers = [];
  for (const workload of workloads) {
    const route = workload.provider;
    if (providers.some((provider) => provider.id === route)) continue;
    const provider = PROVIDERS[PROVIDER_ROUTES[route].provider];
    providers.push({ id: route, configured: true,
      paid_fallback: provider?.paid_fallback_allowed === true });
  }
  return {
    schema_version: 2,
    status: "ok",
    human_summary: "Adapter readiness checked.",
    machine_state: {
      providers,
      workloads: workloads.map(({ id }) => id),
      owner_selected_training: {
        profile_configured: true,
        control_plane_configured: true,
        admission_enabled: true,
        profile_fingerprint: "a".repeat(64),
        ready: true,
        blocker: null,
      },
    },
    next_allowed_actions: ["experiment_prepare"],
    blocking_reason: null,
  };
}

test("adapter capabilities accept the exact catalog-derived read model", () => {
  assert.equal(isProviderAdapterCapabilities(capabilities()), true);
});

test("adapter capabilities reject unknown state/provider fields and catalog drift", () => {
  const extraState = capabilities();
  extraState.machine_state.budget_policy = { state: "ready" };
  assert.equal(isProviderAdapterCapabilities(extraState), false);

  const extraProvider = capabilities();
  extraProvider.machine_state.providers[0].budget_limit = "999";
  assert.equal(isProviderAdapterCapabilities(extraProvider), false);

  const changedWorkload = capabilities();
  changedWorkload.machine_state.workloads[0] = "unregistered";
  assert.equal(isProviderAdapterCapabilities(changedWorkload), false);

  const paidFallback = capabilities();
  paidFallback.machine_state.providers[0].paid_fallback = true;
  assert.equal(isProviderAdapterCapabilities(paidFallback), false);
});
