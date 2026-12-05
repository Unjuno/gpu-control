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
    assert.match(startBlocked.machine_state.setup_guide_url, /CHATGPT_SETUP\.md#connecting-owner-repositories-on-github$/);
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
    assert.doesNotMatch(byName.get("experiment_capabilities").description, /Colab|colab/);
    assert.equal([...byName.keys()].some((name) => name.startsWith("colab_")), false);
  } finally { close(); }
});

test("GitHub connection status distinguishes GPU Control linkage from browser sign-in and App installation", async () => {
  const { close, DB } = createMigratedSitesDatabase();
  try {
    const env = { ...environment(), DB,
      GITHUB_APP_ID: "12345", GITHUB_APP_SLUG: "gpu-control", GITHUB_APP_PRIVATE_KEY: "test-key-material",
      GITHUB_APP_CLIENT_ID: "Iv1.test", GITHUB_APP_CLIENT_SECRET: "x".repeat(32),
      GITHUB_APP_OAUTH_CALLBACK_URL: "https://site.invalid/github/oauth/callback",
      GITHUB_APP_TOKEN_ENCRYPTION_KEY: "A".repeat(43),
    };
    const call = async (name) => {
      const response = await callMcpTool(worker, env, "test-owner", name, {});
      return JSON.parse((await response.json()).result.content[0].text);
    };

    const status = await call("github_connection_status");
    assert.equal(status.status, "ok");
    assert.equal(status.machine_state.connected, false);
    assert.equal(status.machine_state.configured, true);
    assert.equal(status.machine_state.setup_configured, true);
    assert.deepEqual(status.next_allowed_actions, ["github_connection_start"]);
    assert.match(status.human_summary, /GPU Control内のGitHubアカウント連携がまだ保存されていません/);
    assert.match(status.human_summary, /ブラウザーでGitHubにログイン済みか/);

    const repositories = await call("github_repositories");
    assert.equal(repositories.status, "blocked");
    assert.equal(repositories.blocking_reason, "GITHUB_CONNECTION_REQUIRED");
    assert.equal(repositories.human_summary, status.human_summary);
    assert.match(repositories.human_summary, /GitHub Appをインストール済みか/);

    const start = await call("github_connection_start");
    assert.equal(start.status, "ok");
    assert.equal(start.machine_state.repository_selection, "pending_user_choice");
    assert.match(start.human_summary, /リンク自体はrepository scopeを選択しません/);

    const listed = await worker.fetch(new Request("https://site.invalid/mcp", { method: "POST",
      headers: { "content-type": "application/json", "oai-authenticated-user-id": "test-owner" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/list", params: {} }) }), env);
    const body = await listed.json();
    const byName = new Map(body.result.tools.map((tool) => [tool.name, tool]));
    assert.match(byName.get("github_connection_status").description, /does not report browser sign-in state/);
    assert.match(byName.get("github_repositories").description, /does not mean ChatGPT or the browser is signed out/);
    assert.match(byName.get("github_connection_start").description, /link does not choose a repository scope/);
    assert.match(byName.get("github_connection_start").description, /actual scope is verified and returned only after GitHub completes installation and user authorization/);
  } finally { close(); }
});

test("retired Colab calls are rejected without creating connections or exposing a provider route", async () => {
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
    for (const name of ["colab_connection_status", "colab_capabilities", "colab_connection_start", "colab_connection_disconnect"]) {
      assert.deepEqual(await call("test-owner", name), { error: "PROVIDER_RETIRED", isError: true });
    }
    assert.deepEqual(await call("test-owner", "experiment_prepare", { provider: "google_colab", repository: "owner/repo" }),
      { error: "PROVIDER_RETIRED", isError: true });
    assert.deepEqual(await call("test-owner", "experiment_submit", {
      run_id: "1".repeat(16), plan_fingerprint: "2".repeat(32),
      provider_approved_plan: { provider: "google_colab" },
    }), { error: "PROVIDER_RETIRED", isError: true });

    const listed = await worker.fetch(new Request("https://site.invalid/mcp", { method: "POST",
      headers: { "content-type": "application/json", "oai-authenticated-user-id": "test-owner" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 2, method: "tools/list", params: {} }) }), env);
    const tools = new Map((await listed.json()).result.tools.map((tool) => [tool.name, tool]));
    for (const name of ["colab_connection_start", "colab_connection_status", "colab_connection_disconnect", "colab_capabilities"])
      assert.equal(tools.has(name), false, `${name} is not advertised`);
  } finally { close(); }
});
