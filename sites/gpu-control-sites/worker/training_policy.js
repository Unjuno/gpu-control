import { PROVIDERS } from "./provider_catalog.js";

/** Authoritative bounds for the reviewed MAP and owner-selected training lanes. */
const modalBudgetCeiling = PROVIDERS.modal.sites_budget_ceiling;

export const MAP_TRAINING_MAX_COST_MICROUSD = 250_000;
export const MAP_TRAINING_MAX_RUNTIME_SECONDS = 120;
export const MAP_TRAINING_MAX_MONTHLY_MICROUSD = 1_000_000;
export const MAP_TRAINING_WORKSPACE_USAGE_LIMIT_USD = "1.00";
export const OWNER_TRAINING_MAX_MONTHLY_MICROUSD = modalBudgetCeiling.monthly_limit_microusd;
export const OWNER_TRAINING_MAX_COST_MICROUSD = modalBudgetCeiling.per_run_limit_microusd;

export const DEFAULT_MAP_EXECUTION = Object.freeze({
  dataset: "papers",
  run_name: "map44m",
  steps: 100000,
});
