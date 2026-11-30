export { MCP_RESULT_SCHEMA_VERSION, MCP_RESULT_STATUSES } from "./mcp_result_contract.js";
import { MCP_RESULT_SCHEMA_VERSION, MCP_RESULT_STATUSES } from "./mcp_result_contract.js";
const RESULT_STATUSES = new Set(MCP_RESULT_STATUSES);

/** Validate the versioned result envelope; optionally accept fields the local normalizer fills. */
export function isMcpResultEnvelope(value, { allowMissingDefaults = false } = {}) {
  if (!value || typeof value !== "object" || Array.isArray(value) ||
      value.schema_version !== MCP_RESULT_SCHEMA_VERSION || !RESULT_STATUSES.has(value.status) ||
      typeof value.human_summary !== "string" || !value.machine_state ||
      typeof value.machine_state !== "object" || Array.isArray(value.machine_state)) return false;

  if (allowMissingDefaults && value.next_allowed_actions === undefined) {
    // The local normalizer supplies the empty action list.
  } else if (!Array.isArray(value.next_allowed_actions) ||
      !value.next_allowed_actions.every((action) => typeof action === "string")) {
    return false;
  }

  if (allowMissingDefaults && value.blocking_reason === undefined) return true;
  return value.blocking_reason === null || typeof value.blocking_reason === "string";
}

/** Normalize domain results to the one public envelope without leaking arrays as objects. */
export function normalizeMcpToolResult(name, value) {
  if (isMcpResultEnvelope(value, { allowMissingDefaults: true })) {
    return { next_allowed_actions: [], blocking_reason: null, ...value };
  }
  return {
    schema_version: MCP_RESULT_SCHEMA_VERSION,
    status: value?.status === "blocked" ? "blocked" : "ok",
    human_summary: typeof value?.human_summary === "string" ? value.human_summary : `${name} completed.`,
    machine_state: value && typeof value === "object" && !Array.isArray(value) ? value : { value },
    next_allowed_actions: [],
    blocking_reason: null,
  };
}
