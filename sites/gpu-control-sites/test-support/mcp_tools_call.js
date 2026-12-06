/** Invoke one authenticated MCP tools/call request against the Worker. */
export function callMcpTool(worker, env, user, name, args, { id = 99, url = "https://site.invalid/mcp" } = {}) {
  return worker.fetch(new Request(url, {
    method: "POST",
    headers: { "content-type": "application/json", "oai-authenticated-user-id": user },
    body: JSON.stringify({ jsonrpc: "2.0", id, method: "tools/call", params: { name, arguments: args } }),
  }), env);
}
