import assert from "node:assert/strict";
import test from "node:test";
import { environment, worker } from "../test-support/worker_integration_fixtures.js";
import { callMcpTool } from "../test-support/mcp_tools_call.js";
import { createMigratedSitesDatabase } from "../test-support/migrated_sites_database.js";

test("GitHub App connection tools are owner-scoped and fail closed until configured", async () => {
  const { close, DB } = createMigratedSitesDatabase();
  try {
    const env = { ...environment(), GPU_CONTROL_ALLOWED_USER_IDS: "test-owner", DB };
    const call = async (user, name) => {
      const response = await callMcpTool(worker, env, user, name, {});
      return JSON.parse((await response.json()).result.content[0].text);
    };
    assert.equal((await callMcpTool(worker, env, "unauthorized", "github_connection_status", {})).status, 403);
    const startBlocked = await call("test-owner", "github_connection_start");
    assert.equal(startBlocked.blocking_reason, "GITHUB_APP_NOT_CONFIGURED");
    assert.equal(startBlocked.machine_state.setup_required, true);
    assert.match(startBlocked.machine_state.setup_guide_url, /CHATGPT_SETUP\.md#connecting-an-owner-selected-github-repository$/);
    const connectionStatus = await call("test-owner", "github_connection_status");
    assert.equal(connectionStatus.status, "blocked");
    assert.equal(connectionStatus.blocking_reason, "GITHUB_APP_NOT_CONFIGURED");
    assert.deepEqual(connectionStatus.machine_state, { configured: false, setup_configured: false, connected: false,
      setup_required: true, setup_guide_url: startBlocked.machine_state.setup_guide_url });

    env.GITHUB_APP_ID = "12345";
    env.GITHUB_APP_SLUG = "gpu-control";
    env.GITHUB_APP_PRIVATE_KEY = "test-key-material";
    const oauthSetupBlocked = await call("test-owner", "github_connection_status");
    assert.equal(oauthSetupBlocked.status, "blocked");
    assert.equal(oauthSetupBlocked.blocking_reason, "GITHUB_APP_NOT_CONFIGURED");
    assert.equal(oauthSetupBlocked.machine_state.configured, true);
    assert.equal(oauthSetupBlocked.machine_state.setup_configured, false);
    assert.equal(oauthSetupBlocked.machine_state.setup_required, true);
    assert.equal(oauthSetupBlocked.machine_state.setup_guide_url, startBlocked.machine_state.setup_guide_url);
    assert.deepEqual(oauthSetupBlocked.next_allowed_actions, []);

    const repos = await call("test-owner", "github_repositories");
    assert.equal(repos.blocking_reason, "GITHUB_APP_NOT_CONFIGURED");
    assert.deepEqual(repos.machine_state.repositories, []);
    assert.equal((await call("test-owner", "github_connection_disconnect")).machine_state.disconnected, true);

    const listed = await worker.fetch(new Request("https://site.invalid/mcp", { method: "POST",
      headers: { "content-type": "application/json", "oai-authenticated-user-id": "test-owner" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/list", params: {} }) }), env);
    const body = await listed.json();
    const byName = new Map(body.result.tools.map((tool) => [tool.name, tool]));
    assert.ok(byName.has("github_connection_start"));
    assert.equal(byName.get("github_repositories").annotations.readOnlyHint, true);
    assert.equal(byName.get("github_connection_disconnect").annotations.destructiveHint, true);
    assert.match(byName.get("experiment_capabilities").description, /colab_capabilities/);
    assert.match(byName.get("experiment_capabilities").description, /Google Colab readiness reports owner OAuth connection/);
  } finally { close(); }
});

test("Google Colab connection tools are reachable through authenticated MCP and fail closed until configured", async () => {
  const { close, DB } = createMigratedSitesDatabase();
  try {
    const env = { ...environment(), GPU_CONTROL_ALLOWED_USER_IDS: "test-owner", DB };
    const call = async (user, name, args = {}) => {
      const response = await callMcpTool(worker, env, user, name, args);
      if (response.status !== 200) return { httpStatus: response.status };
      const body = await response.json();
      if (!body.result) return { isError: true, code: body.error?.code };
      return { ...JSON.parse(body.result.content[0].text), isError: body.result.isError };
    };
    assert.equal((await call("unauthorized", "colab_connection_status")).httpStatus, 403);
    assert.deepEqual((await call("test-owner", "colab_connection_status")).machine_state,
      { configured: false, connected: false });
    assert.equal((await call("test-owner", "colab_capabilities")).blocking_reason,
      "GOOGLE_COLAB_OAUTH_NOT_CONFIGURED");
    assert.equal((await call("test-owner", "colab_connection_start")).blocking_reason,
      "GOOGLE_COLAB_OAUTH_NOT_CONFIGURED");
    assert.equal((await call("test-owner", "colab_connection_disconnect")).machine_state.disconnected, false);
    assert.deepEqual(await call("test-owner", "colab_connection_status", { extra: true }),
      { error: "INVALID_ARGUMENTS", isError: true });

    const listed = await worker.fetch(new Request("https://site.invalid/mcp", { method: "POST",
      headers: { "content-type": "application/json", "oai-authenticated-user-id": "test-owner" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 2, method: "tools/list", params: {} }) }), env);
    const tools = new Map((await listed.json()).result.tools.map((tool) => [tool.name, tool]));
    for (const name of ["colab_connection_start", "colab_connection_status", "colab_connection_disconnect", "colab_capabilities"])
      assert.ok(tools.has(name), `${name} is advertised`);
  } finally { close(); }
});
