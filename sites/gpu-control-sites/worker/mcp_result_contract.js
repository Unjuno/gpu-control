// Generated from modal/contracts/mcp-result-envelope.json by scripts/generate_mcp_result_contract.mjs.
export const MCP_RESULT_SCHEMA_VERSION = 2;
export const MCP_RESULT_STATUSES = Object.freeze(["blocked","pending","ok","error"]);
export const MCP_RESULT_OUTPUT_SCHEMA = Object.freeze({"type":"object","properties":{"schema_version":{"type":"integer","const":2},"status":{"type":"string","enum":["blocked","pending","ok","error"]},"human_summary":{"type":"string"},"machine_state":{"type":"object","additionalProperties":true},"next_allowed_actions":{"type":"array","items":{"type":"string"}},"blocking_reason":{"type":["string","null"]}},"required":["schema_version","status","human_summary","machine_state","next_allowed_actions","blocking_reason"],"additionalProperties":true});
