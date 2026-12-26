/**
 * Current policy boundary for provider integrations that no longer execute.
 * Historical storage readers may use these identifiers to recognize old rows;
 * active routing must use the predicates below instead of string literals.
 */
export const RETIRED_COLAB_PROVIDER_ID = "google_colab";
export const RETIRED_COLAB_WORKLOAD_ID = "owner-selected-colab-training-v1";

export const RETIRED_COLAB_TOOL_NAMES = Object.freeze([
  "colab_connection_start",
  "colab_connection_status",
  "colab_connection_disconnect",
  "colab_capabilities",
]);

const RETIRED_TOOL_NAMES = new Set(RETIRED_COLAB_TOOL_NAMES);

export function isRetiredProvider(provider) {
  return provider === RETIRED_COLAB_PROVIDER_ID;
}

export function isRetiredColabToolName(name) {
  return RETIRED_TOOL_NAMES.has(name);
}

export function isRetiredProviderCall(name, args) {
  return isRetiredColabToolName(name) ||
    (name === "experiment_prepare" && isRetiredProvider(args?.provider)) ||
    (name === "experiment_submit" && isRetiredProvider(args?.provider_approved_plan?.provider));
}
