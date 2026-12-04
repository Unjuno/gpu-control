import { CURRENT_MCP_VERSION, LEGACY_MCP_VERSIONS, MCP_META_PREFIX } from "./mcp_protocol.js";
import { normalizeMcpToolResult } from "./mcp_result_envelope.js";

export { normalizeMcpToolResult } from "./mcp_result_envelope.js";

function json(data) {
  return new Response(JSON.stringify(data), { headers: {
    "content-type": "application/json; charset=utf-8", "cache-control": "no-store",
  } });
}

/** Build the MCP success projection without changing the domain result envelope. */
export function mcpToolSuccessResponse(id, name, value, protocolVersion) {
  const toolResult = normalizeMcpToolResult(name, value);
  const result = { content: [{ type: "text", text: JSON.stringify(toolResult) }], isError: false };
  if (protocolVersion !== LEGACY_MCP_VERSIONS[0]) result.structuredContent = toolResult;
  if (protocolVersion === CURRENT_MCP_VERSION) {
    result.resultType = "complete";
    result._meta = { [`${MCP_META_PREFIX}serverInfo`]: { name: "gpu-control-sites", version: "0.1.0" } };
  }
  return json({ jsonrpc: "2.0", id, result });
}

/** Build the stable MCP tool-call error projection from an already sanitized code. */
export function mcpToolErrorResponse(id, code) {
  return json({ jsonrpc: "2.0", id, result: {
    isError: true,
    content: [{ type: "text", text: JSON.stringify({ error: code }) }],
  } });
}
