import assert from "node:assert/strict";
import test from "node:test";
import { CURRENT_MCP_VERSION, LEGACY_MCP_VERSIONS, parseMcpProtocolRequest } from "./mcp_protocol.js";
import { listMcpTools } from "./mcp_tool_contract.js";

const origin = "https://gpu-control.example";
const readPrincipal = { scopes: ["experiments:read"] };
const readJson = async (request) => request.json();
function request(message, headers = {}) {
  return new Request(`${origin}/mcp`, { method: "POST", headers: { "content-type": "application/json", ...headers },
    body: JSON.stringify(message) });
}

test("MCP protocol negotiation defaults to the oldest supported client version", async () => {
  const parsed = await parseMcpProtocolRequest(request({ jsonrpc: "2.0", id: 1, method: "tools/list", params: {} }),
    readPrincipal, readJson);
  assert.equal(parsed.requestedVersion, LEGACY_MCP_VERSIONS[0]);
});

test("MCP rejects unsupported versions and current-version metadata mismatches", async () => {
  const unsupported = await parseMcpProtocolRequest(request({ jsonrpc: "2.0", id: 2, method: "tools/list" }, {
    "mcp-protocol-version": "2099-01-01",
  }), readPrincipal, readJson);
  assert.equal(unsupported.response.status, 400);
  assert.equal((await unsupported.response.json()).error.code, -32022);

  const mismatch = await parseMcpProtocolRequest(request({ jsonrpc: "2.0", id: 3, method: "tools/list",
    params: { _meta: { "io.modelcontextprotocol/protocolVersion": CURRENT_MCP_VERSION,
      "io.modelcontextprotocol/clientCapabilities": {} } } }, { "mcp-protocol-version": CURRENT_MCP_VERSION,
    "mcp-method": "tools/call" }), readPrincipal, readJson);
  assert.equal(mismatch.response.status, 400);
  assert.equal((await mismatch.response.json()).error.code, -32020);
});

test("MCP scopes distinguish read-only calls from prepare and submit", async () => {
  const readCall = await parseMcpProtocolRequest(request({ jsonrpc: "2.0", id: 4, method: "tools/call",
    params: { name: "experiment_list", arguments: {} } }), readPrincipal, readJson);
  assert.equal(readCall.message.method, "tools/call");

  const writeCall = await parseMcpProtocolRequest(request({ jsonrpc: "2.0", id: 5, method: "tools/call",
    params: { name: "experiment_prepare", arguments: {} } }), readPrincipal, readJson);
  assert.equal(writeCall.response.status, 403);
  assert.match(writeCall.response.headers.get("www-authenticate"), /scope="experiments:execute"/);
});

test("external OAuth requires explicit delegation and private-account consent", async () => {
  const call = (name, principal) => parseMcpProtocolRequest(request({jsonrpc:'2.0',id:20,
    method:'tools/call',params:{name,arguments:{}}}),principal,readJson);
  const legacy={auth_method:'mcp_oauth',scopes:['experiments:read','experiments:execute']};
  for (const name of ['experiment_submit','training_submit','training_status','experiment_status','experiment_result','experiment_reconcile']) {
    const response=(await call(name,legacy)).response;
    assert.equal(response.status,403);
    assert.match(response.headers.get('www-authenticate'),/experiments:delegated_execute/);
  }
  const privateReader={auth_method:'mcp_oauth',scopes:['experiments:read','account:private_read']};
  for (const {name, annotations} of listMcpTools(CURRENT_MCP_VERSION, LEGACY_MCP_VERSIONS[0])) {
    if (!annotations.readOnlyHint) continue;
    const response=(await call(name,legacy)).response;
    assert.equal(response.status,403);
    assert.match(response.headers.get('www-authenticate'),/account:private_read/);
    assert.equal((await call(name,privateReader)).message.method,'tools/call');
  }
  assert.equal((await call('training_submit',privateReader)).response.status,403);
  const delegated={auth_method:'mcp_oauth',scopes:[...legacy.scopes,'experiments:delegated_execute','account:private_read']};
  assert.equal((await call('training_submit',delegated)).message.method,'tools/call');
  assert.equal((await call('github_repositories',delegated)).message.method,'tools/call');
  assert.equal((await call('experiment_list',delegated)).message.method,'tools/call');
  const native={auth_method:'chatgpt_sites',scopes:['experiments:read','experiments:execute']};
  assert.equal((await call('training_submit',native)).message.method,'tools/call');
});

test("OAuth discovery stays available but account capabilities require separate private consent", async () => {
  const read = ["experiments:read"];
  const execute = [...read, "experiments:execute", "experiments:delegated_execute"];
  const parse = (method, scopes, auth_method = "mcp_oauth") => parseMcpProtocolRequest(
    request({ jsonrpc: "2.0", id: 21, method,
      params: method === "tools/call" ? { name: "experiment_capabilities", arguments: {} } : {} }),
    { auth_method, scopes }, readJson);
  for (const scopes of [read, execute]) {
    assert.equal((await parse("tools/list", scopes)).message.method, "tools/list");
    const { response } = await parse("tools/call", scopes);
    assert.equal(response.status, 403);
    assert.match(response.headers.get("www-authenticate"), /scope="account:private_read"/);
    assert.equal(await response.text(), "");
    assert.equal((await parse("tools/call", [...scopes, "account:private_read"])).message.method, "tools/call");
  }
  assert.equal((await parse("tools/call", read, "chatgpt_sites")).message.method, "tools/call");
  assert.equal((await parse("tools/call", "experiments:read account:private_read")).response.status, 403);
});

test("MCP rejects malformed tool names before choosing a scope or dispatching", async () => {
  const principal = { auth_method: "mcp_oauth",
    scopes: ["experiments:read", "experiments:execute", "experiments:delegated_execute"] };
  for (const name of [null, 1, {}, ["experiment_capabilities"], ["training_status"]]) {
    const { response } = await parseMcpProtocolRequest(request({ jsonrpc: "2.0", id: 22,
      method: "tools/call", params: { name, arguments: {} } }), principal, readJson);
    assert.equal((await response.json()).error.code, -32602);
  }
});
