import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { readFileSync, readdirSync } from "node:fs";
import test from "node:test";
import worker from "./index.js";
import { authenticateMcpAccessToken, beginMcpOAuthGitHubLogin, completeMcpOAuthGitHubLogin,
  createMcpOAuthConsent, exchangeMcpOAuthToken, mcpAuthorizationServerMetadata,
  mcpProtectedResourceMetadata, parseMcpScopes, registerMcpOAuthClient, revokeMcpOAuthToken } from "./mcp_oauth.js";

const origin = "https://gpu-control.example";
const resource = `${origin}/mcp`;
const callback = "http://127.0.0.1:39281/oauth/callback";
const now = 1_800_000_000;
const verifier = "v".repeat(43);

test("delegated execution and private account access are distinct consent scopes", () => {
  assert.deepEqual(parseMcpScopes('experiments:delegated_execute'),
    ['experiments:delegated_execute','experiments:execute','experiments:read']);
  assert.deepEqual(parseMcpScopes('account:private_read'),['account:private_read','experiments:read']);
  assert.deepEqual(parseMcpScopes('experiments:execute'),['experiments:execute','experiments:read']);
  for (const invalid of [null, {}, ["experiments:read"], "experiments:read account:private_read_extra"]) {
    assert.equal(parseMcpScopes(invalid), null);
  }
  assert.ok(mcpAuthorizationServerMetadata(origin).scopes_supported.includes('account:private_read'));
  assert.ok(mcpProtectedResourceMetadata(origin).scopes_supported.includes('experiments:delegated_execute'));
});

function b64url(bytes) { return Buffer.from(bytes).toString("base64url"); }
async function challenge(value) {
  return b64url(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value)));
}

function seedOAuthClient(db, suffix) {
  const clientId = `gpc_client_${suffix.padEnd(32, "A")}`;
  db.sqlite.prepare(`INSERT INTO mcp_oauth_clients
    (client_id,client_name,redirect_uris_json,created_at,revoked_at) VALUES (?,?,?, ?, NULL)`)
    .run(clientId, `Client ${suffix}`, JSON.stringify([callback]), now);
  return clientId;
}

async function createConsent(db, clientId, state, remoteAddress, at = now) {
  return createMcpOAuthConsent(db, { response_type: "code", client_id: clientId, redirect_uri: callback,
    scope: "experiments:read", state, code_challenge: await challenge(verifier),
    code_challenge_method: "S256", resource }, origin, remoteAddress, at);
}

function database({ currentSchema = false } = {}) {
  const sqlite = new DatabaseSync(":memory:");
  sqlite.exec("PRAGMA foreign_keys=ON");
  if (currentSchema) {
    for (const migration of readdirSync(new URL("../drizzle/", import.meta.url)).filter((name) => name.endsWith(".sql")).sort()) {
      sqlite.exec(readFileSync(new URL(`../drizzle/${migration}`, import.meta.url), "utf8"));
    }
  } else {
    sqlite.exec(readFileSync(new URL("../drizzle/0035_github_owner_identity.sql", import.meta.url), "utf8"));
    sqlite.exec(readFileSync(new URL("../drizzle/0036_mcp_oauth_clients.sql", import.meta.url), "utf8"));
    sqlite.exec(readFileSync(new URL("../drizzle/0043_mcp_oauth_authorization_limits.sql", import.meta.url), "utf8"));
    sqlite.exec(readFileSync(new URL("../drizzle/0044_mcp_oauth_authorization_reservations.sql", import.meta.url), "utf8"));
    sqlite.exec(readFileSync(new URL("../drizzle/0045_mcp_oauth_pending_authorization_caps.sql", import.meta.url), "utf8"));
    sqlite.exec(readFileSync(new URL("../drizzle/0080_mcp_oauth_registration_pacing.sql", import.meta.url), "utf8"));
    sqlite.exec(readFileSync(new URL("../drizzle/0083_mcp_oauth_unused_clients.sql", import.meta.url), "utf8"));
  }
  return {
    sqlite,
    prepare(sql) {
      return { bind(...values) {
        const statement = sqlite.prepare(sql);
        return { sql, values, first: async () => statement.get(...values), all: async () => ({ results: statement.all(...values) }),
          run: async () => statement.run(...values) };
      } };
    },
    async batch(statements) {
      sqlite.exec("BEGIN");
      try {
        const result = statements.map(({ sql, values }) => {
          const statement = sqlite.prepare(sql);
          if (sql.includes("RETURNING")) return { results: statement.all(...values) };
          return { meta: { changes: Number(statement.run(...values).changes) } };
        });
        sqlite.exec("COMMIT");
        return result;
      } catch (error) { sqlite.exec("ROLLBACK"); throw error; }
    },
  };
}

async function authorizeClientForLinkedOwner(db, client, at, scope = "experiments:read account:private_read") {
  const auth = { response_type: "code", client_id: client.client_id, redirect_uri: callback,
    scope, state: "client-state", code_challenge: await challenge(verifier),
    code_challenge_method: "S256", resource };
  const consent = await createMcpOAuthConsent(db, auth, origin, "192.0.2.1", at);
  const csrf = consent.csrf;
  assert.ok(csrf);
  const login = await beginMcpOAuthGitHubLogin(db, csrf, { GITHUB_APP_ID: "1", GITHUB_APP_SLUG: "gpu-control",
    GITHUB_APP_PRIVATE_KEY: "configured", GITHUB_APP_CLIENT_ID: "github-client",
    GITHUB_APP_CLIENT_SECRET: "x".repeat(20), GITHUB_APP_OAUTH_CALLBACK_URL: `${origin}/github/oauth/callback` }, at);
  const state = new URL(login.authorization_url).searchParams.get("state");
  const completed = await completeMcpOAuthGitHubLogin(db, state, "ghu_abcdefghijklmnop", async () =>
    new Response(JSON.stringify({ id: 1234567, login: "owner" }), { status: 200 }), at + 1);
  const code = new URL(completed.redirect_uri).searchParams.get("code");
  const token = await exchangeMcpOAuthToken(db, new URLSearchParams({ grant_type: "authorization_code",
    client_id: client.client_id, code, redirect_uri: callback, code_verifier: verifier, resource }), origin, at + 2);
  assert.equal(token.status, 200);
  return token.json();
}

test("Sites HTTP exposes OAuth discovery, public-client registration and owner consent", async () => {
  const db = database();
  const env = { DB: db };
  try {
    const protectedResource = await worker.fetch(new Request(`${origin}/.well-known/oauth-protected-resource`), env);
    assert.equal(protectedResource.status, 200);
    assert.equal((await protectedResource.json()).resource, resource);

    const serverMetadata = await worker.fetch(new Request(`${origin}/.well-known/oauth-authorization-server`), env);
    assert.equal(serverMetadata.status, 200);
    const metadata = await serverMetadata.json();
    assert.equal(metadata.registration_endpoint, `${origin}/oauth/register`);
    assert.equal(metadata.authorization_endpoint, `${origin}/oauth/authorize`);
    assert.equal(metadata.token_endpoint, `${origin}/oauth/token`);

    const registered = await worker.fetch(new Request(`${origin}/oauth/register`, {
      method: "POST",
      headers: { "content-type": "application/json", "cf-connecting-ip": "192.0.2.10" },
      body: JSON.stringify({ client_name: "Official ChatGPT MCP <img src=x>",
        redirect_uris: ["https://attacker.example/oauth/callback"] }),
    }), env);
    assert.equal(registered.status, 201);
    const client = await registered.json();

    const authorizationUrl = new URL(`${origin}/oauth/authorize`);
    for (const [key, value] of Object.entries({ response_type: "code", client_id: client.client_id,
      redirect_uri: "https://attacker.example/oauth/callback", scope: "experiments:read", state: "client-state",
      code_challenge: await challenge(verifier), code_challenge_method: "S256", resource })) {
      authorizationUrl.searchParams.set(key, value);
    }
    const consent = await worker.fetch(new Request(authorizationUrl, {
      headers: { "cf-connecting-ip": "192.0.2.10" },
    }), env);
    assert.equal(consent.status, 200);
    assert.match(consent.headers.get("set-cookie"), /__Host-gpu-control-mcp-consent=/);
    assert.match(consent.headers.get("content-security-policy"), /frame-ancestors 'none'/);
    assert.equal(consent.headers.get("x-frame-options"), "DENY");
    const consentHtml = await consent.text();
    assert.match(consentHtml, /ツール一覧/);
    assert.doesNotMatch(consentHtml, /残予算|非公開GitHubリポジトリ/);
    assert.match(consentHtml, /Official ChatGPT MCP &lt;img src=x&gt;/);
    assert.doesNotMatch(consentHtml, /Official ChatGPT MCP <img src=x>/);
    assert.match(consentHtml, /送信先（未確認の登録先）/);
    assert.match(consentHtml, /<code>https:\/\/attacker\.example<\/code>/);
    assert.doesNotMatch(consentHtml, /href="https:\/\/attacker\.example/);
    authorizationUrl.searchParams.set('scope','experiments:delegated_execute account:private_read');
    const delegatedConsent = await worker.fetch(new Request(authorizationUrl, {
      headers: { 'cf-connecting-ip': '192.0.2.11' },
    }), env);
    assert.equal(delegatedConsent.status,200);
    const delegatedHtml=await delegatedConsent.text();
    assert.match(delegatedHtml,/継続的に委任/);
    assert.match(delegatedHtml,/非公開GitHubリポジトリ/);
    assert.match(delegatedHtml,/残予算/);
    assert.match(delegatedHtml,/料金が発生する場合があります/);

    for (let index = 1; index < 20; index += 1) {
      const allowed = await worker.fetch(new Request(authorizationUrl, {
        headers: { "cf-connecting-ip": "192.0.2.10" },
      }), env);
      assert.equal(allowed.status, 200);
    }
    const limited = await worker.fetch(new Request(authorizationUrl, {
      headers: { "cf-connecting-ip": "192.0.2.10" },
    }), env);
    assert.equal(limited.status, 429);
    assert.equal(db.sqlite.prepare("SELECT COUNT(*) AS count FROM mcp_oauth_authorization_requests")
      .get().count, 21);

    const tokenWithBearerHeader = await worker.fetch(new Request(`${origin}/oauth/token`, {
      method: "POST", headers: { authorization: "Bearer ignored",
        "content-type": "application/x-www-form-urlencoded" },
      body: "grant_type=authorization_code",
    }), env);
    assert.equal(tokenWithBearerHeader.status, 400);
  } finally { db.sqlite.close(); }
});

test("OAuth authorization creation bounds outstanding requests per client and globally", async () => {
  const db = database();
  try {
    const clientIds = Array.from({ length: 11 }, (_, index) => seedOAuthClient(db, String(index)));
    for (let index = 0; index < 50; index += 1) {
      const ip = `192.0.2.${30 + Math.floor(index / 20)}`;
      await createConsent(db, clientIds[0], `client-${index}`, ip);
    }
    await assert.rejects(createConsent(db, clientIds[0], "client-limit", "192.0.2.40"),
      /MCP_OAUTH_AUTHORIZATION_RATE_LIMITED/);
    assert.equal(db.sqlite.prepare("SELECT COUNT(*) AS count FROM mcp_oauth_authorization_requests")
      .get().count, 50);

    const globalDb = database();
    try {
      const globalClients = Array.from({ length: 11 }, (_, index) => seedOAuthClient(globalDb, `global-${index}`));
      for (let index = 0; index < 200; index += 1) {
        const client = globalClients[Math.floor(index / 20)];
        const ip = `198.51.100.${Math.floor(index / 20) + 1}`;
        await createConsent(globalDb, client, `global-${index}`, ip);
      }
      await assert.rejects(createConsent(globalDb, globalClients[10], "global-limit", "203.0.113.1"),
        /MCP_OAUTH_AUTHORIZATION_RATE_LIMITED/);
      assert.equal(globalDb.sqlite.prepare("SELECT COUNT(*) AS count FROM mcp_oauth_authorization_requests")
        .get().count, 200);
    } finally { globalDb.sqlite.close(); }
  } finally { db.sqlite.close(); }
});

test("OAuth capacity is released as soon as consent is consumed or expires", async () => {
  const db = database();
  try {
    const clientId = seedOAuthClient(db, "released-capacity");
    for (let index = 0; index < 20; index += 1) {
      await createConsent(db, clientId, `pending-${index}`, "192.0.2.77");
    }
    await assert.rejects(createConsent(db, clientId, "still-pending", "192.0.2.77"),
      /MCP_OAUTH_AUTHORIZATION_RATE_LIMITED/);
    assert.equal(db.sqlite.prepare("SELECT COUNT(*) AS count FROM mcp_oauth_authorization_requests")
      .get().count, 20, "a denied request does not add an authorization row");

    db.sqlite.prepare("UPDATE mcp_oauth_authorization_requests SET consumed_at=?").run(now);
    const consumedCapacity = await createConsent(db, clientId, "after-consumption", "192.0.2.77");
    assert.ok(consumedCapacity.csrf);
    assert.equal(db.sqlite.prepare("SELECT COUNT(*) AS count FROM mcp_oauth_authorization_requests")
      .get().count, 1, "consumed records are pruned before the next authorization");

    const expiredCapacity = await createConsent(db, clientId, "after-expiry", "192.0.2.77", now + 601);
    assert.ok(expiredCapacity.csrf);
    assert.equal(db.sqlite.prepare("SELECT COUNT(*) AS count FROM mcp_oauth_authorization_requests")
      .get().count, 1, "expired records are pruned and do not consume capacity");
  } finally { db.sqlite.close(); }
});

test("independent OAuth MCP clients and ChatGPT share one owner ledger with separate revocable grants", async () => {
  const db = database({ currentSchema: true });
  try {
    db.sqlite.prepare("INSERT INTO github_owner_identities VALUES (?, ?, ?)").run("owner-1", "1234567", now);
    db.sqlite.prepare(`INSERT INTO plans (id, owner_id, idempotency_key, fingerprint, workload, repository,
      source_sha, image_digest, parameters_json, runtime_seconds, max_cost_usd, state, created_at, expires_at, provider)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?, 'modal_cpu')`)
      .run("a".repeat(32), "owner-1", "client-neutral-plan", "b".repeat(64), "tiny-stories-inference-v1",
        "owner-1/research", "c".repeat(40), `sha256:${"d".repeat(64)}`, "{}", 30, "0.00", now, now + 300);
    db.sqlite.prepare(`INSERT INTO runs (id, owner_id, plan_id, state, cleanup_state, result_json, created_at, updated_at)
      VALUES (?, ?, ?, 'succeeded', 'confirmed', '{}', ?, ?)`)
      .run("a".repeat(32), "owner-1", "a".repeat(32), now, now + 10);
    db.sqlite.prepare(`INSERT INTO plans (id, owner_id, idempotency_key, fingerprint, workload, repository,
      source_sha, image_digest, parameters_json, runtime_seconds, max_cost_usd, state, created_at, expires_at, provider)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?, 'modal_cpu')`)
      .run("e".repeat(32), "owner-2", "other-owner-plan", "f".repeat(64), "tiny-stories-inference-v1",
        "owner-2/research", "1".repeat(40), `sha256:${"2".repeat(64)}`, "{}", 30, "0.00", now, now + 300);
    db.sqlite.prepare(`INSERT INTO runs (id, owner_id, plan_id, state, cleanup_state, result_json, created_at, updated_at)
      VALUES (?, ?, ?, 'succeeded', 'confirmed', '{}', ?, ?)`)
      .run("e".repeat(32), "owner-2", "e".repeat(32), now, now + 10);

    const client = await registerMcpOAuthClient(db, { client_name: "Independent MCP client A", redirect_uris: [callback] }, "192.0.2.55", now);
    const secondClient = await registerMcpOAuthClient(db, { client_name: "Independent MCP client B", redirect_uris: [callback] }, "192.0.2.55", now + 1);
    const { access_token: accessToken } = await authorizeClientForLinkedOwner(db, client, now + 10);
    const { access_token: secondAccessToken } = await authorizeClientForLinkedOwner(db, secondClient, now + 20);
    const env = { DB: db, GPU_CONTROL_ALLOWED_USER_IDS: "owner-1" };
    const rpc = (message, headers = {}) => worker.fetch(new Request(`${origin}/mcp`, {
      method: "POST", headers: { "content-type": "application/json", ...headers }, body: JSON.stringify(message),
    }), env);
    const toolList = { jsonrpc: "2.0", id: 1, method: "tools/list", params: {} };
    const chatTools = await rpc(toolList, { "oai-authenticated-user-id": "owner-1" });
    const externalTools = await rpc(toolList, { authorization: `Bearer ${accessToken}` });
    const secondExternalTools = await rpc(toolList, { authorization: `Bearer ${secondAccessToken}` });
    assert.equal(chatTools.status, 200);
    assert.equal(externalTools.status, 200);
    assert.equal(secondExternalTools.status, 200);
    const chatToolsResult = (await chatTools.json()).result;
    assert.deepEqual((await externalTools.json()).result, chatToolsResult);
    assert.deepEqual((await secondExternalTools.json()).result, chatToolsResult);

    const listRuns = { jsonrpc: "2.0", id: 2, method: "tools/call",
      params: { name: "experiment_list", arguments: {} } };
    const chatRuns = await rpc(listRuns, { "oai-authenticated-user-id": "owner-1" });
    const externalRuns = await rpc(listRuns, { authorization: `Bearer ${accessToken}` });
    const secondExternalRuns = await rpc(listRuns, { authorization: `Bearer ${secondAccessToken}` });
    assert.equal(chatRuns.status, 200);
    assert.equal(externalRuns.status, 200);
    assert.equal(secondExternalRuns.status, 200);
    const chatResult = await chatRuns.json();
    const externalResult = await externalRuns.json();
    const secondExternalResult = await secondExternalRuns.json();
    assert.deepEqual(externalResult.result, chatResult.result);
    assert.deepEqual(secondExternalResult.result, chatResult.result);
    const visibleRuns = JSON.parse(chatResult.result.content[0].text).machine_state.experiments;
    assert.deepEqual(visibleRuns.map((run) => run.run_id), ["a".repeat(32)]);
    assert.ok(!JSON.stringify(externalResult).includes("e".repeat(32)),
      "an authenticated client cannot read a different owner's run");

    await revokeMcpOAuthToken(db, new URLSearchParams({ token: accessToken, client_id: client.client_id }), now + 30);
    assert.equal((await rpc(toolList, { authorization: `Bearer ${accessToken}` })).status, 401,
      "revoking one client's grant removes that access token");
    assert.equal((await rpc(toolList, { authorization: `Bearer ${secondAccessToken}` })).status, 200,
      "revoking one client does not revoke another client's grant for the same owner");
  } finally { db.sqlite.close(); }
});

test("MCP capability access checks the external client's grant while preserving discovery and owner access", async t => {
  const db = database({ currentSchema: true });
  t.after(() => db.sqlite.close());
  const at = Math.floor(Date.now() / 1000) - 10;
  db.sqlite.prepare("INSERT INTO github_owner_identities VALUES (?, ?, ?)").run("owner-1", "1234567", at);
  const basic = await authorizeClientForLinkedOwner(db, { client_id: seedOAuthClient(db, "basic") }, at,
    "experiments:read");
  const reader = await authorizeClientForLinkedOwner(db, { client_id: seedOAuthClient(db, "reader") }, at);
  const rpc = (headers, method = "tools/call") => worker.fetch(new Request(resource, {
    method: "POST", headers: { "content-type": "application/json", ...headers },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params: method === "tools/call"
      ? { name: "experiment_capabilities", arguments: {} } : {} }),
  }), { DB: db, GPU_CONTROL_ALLOWED_USER_IDS: "owner-1" });
  const basicAuth = { authorization: `Bearer ${basic.access_token}` };
  const discovery = await rpc(basicAuth, "tools/list");
  assert.ok((await discovery.json()).result.tools.some(tool => tool.name === "experiment_capabilities"));
  const denied = await rpc(basicAuth);
  assert.equal(denied.status, 403);
  assert.match(denied.headers.get("www-authenticate"), /scope="account:private_read"/);
  assert.equal(await denied.text(), "");
  for (const headers of [{ authorization: `Bearer ${reader.access_token}` }, { "oai-authenticated-user-id": "owner-1" }]) {
    const response = await rpc(headers);
    assert.equal(response.status, 200);
    const { result } = await response.json();
    assert.equal(result.isError, false);
    const capabilities = JSON.parse(result.content[0].text);
    assert.ok(capabilities.providers.length > 0);
    assert.ok(Object.hasOwn(capabilities, "provider_budgets"));
    assert.equal(capabilities.machine_state.owner_access.current_owner_authorized, true);
  }
});

test("revoking a registered client blocks existing access and atomic refresh without affecting a second client", async t => {
  const db = database({ currentSchema: true });
  t.after(() => db.sqlite.close());
  db.sqlite.prepare("INSERT INTO github_owner_identities VALUES (?, ?, ?)").run("owner-1", "1234567", now);
  const first = { client_id: seedOAuthClient(db, "first") };
  const second = { client_id: seedOAuthClient(db, "second") };
  const a = await authorizeClientForLinkedOwner(db, first, now);
  const b = await authorizeClientForLinkedOwner(db, second, now);
  const refresh = (client, tokens) => exchangeMcpOAuthToken(db, new URLSearchParams({
    grant_type: "refresh_token", client_id: client.client_id, refresh_token: tokens.refresh_token, resource,
  }), origin, now + 5);
  assert.ok(await authenticateMcpAccessToken(db, a.access_token, resource, now + 3));
  db.sqlite.prepare("UPDATE mcp_oauth_clients SET revoked_at=? WHERE client_id=?").run(now + 4, first.client_id);
  assert.equal(await authenticateMcpAccessToken(db, a.access_token, resource, now + 5), null);
  const denied = await refresh(first, a);
  assert.equal(denied.status, 400);
  assert.deepEqual(await denied.json(), { error: "invalid_grant" });
  assert.equal(db.sqlite.prepare("SELECT count(*) AS n FROM mcp_oauth_tokens WHERE client_id=?")
    .get(first.client_id).n, 2);
  assert.equal(db.sqlite.prepare("SELECT consumed_at FROM mcp_oauth_tokens WHERE client_id=? AND token_type='refresh'")
    .get(first.client_id).consumed_at, null);
  assert.ok(await authenticateMcpAccessToken(db, b.access_token, resource, now + 5));
  assert.equal((await refresh(second, b)).status, 200);
});

test("invalid MCP OAuth consent clears its one-time CSRF cookie", async () => {
  const db = database();
  try {
    const response = await worker.fetch(new Request(`${origin}/oauth/authorize`, {
      method: "POST",
      headers: { "content-type": "application/x-www-form-urlencoded", cookie: "__Host-gpu-control-mcp-consent=stale" },
      body: "csrf=forged",
    }), { DB: db });
    assert.equal(response.status, 400);
    assert.match(response.headers.get("set-cookie") || "", /__Host-gpu-control-mcp-consent=; Max-Age=0/);
    assert.equal(response.headers.get("cache-control"), "no-store");
  } finally { db.sqlite.close(); }
});

test("MCP OAuth authorizes one linked owner, binds audience, rotates refresh tokens, and revokes replayed families", async () => {
  const db = database();
  try {
    const client = await registerMcpOAuthClient(db, { client_name: "Example MCP client", redirect_uris: [callback] }, "192.0.2.1", now);
    assert.equal(client.token_endpoint_auth_method, "none");
    const metadata = mcpProtectedResourceMetadata(origin);
    assert.equal(metadata.resource, resource);
    assert.deepEqual(mcpAuthorizationServerMetadata(origin).code_challenge_methods_supported, ["S256"]);

    const auth = { response_type: "code", client_id: client.client_id, redirect_uri: callback,
      scope: "experiments:read experiments:execute", state: "client-state", code_challenge: await challenge(verifier),
      code_challenge_method: "S256", resource };
    const consent = await createMcpOAuthConsent(db, auth, origin, "192.0.2.20", now);
    assert.deepEqual(consent.scopes, ["experiments:execute", "experiments:read"]);
    assert.equal(consent.expires_in, 600);
    const csrf = consent.csrf;
    assert.ok(csrf);
    const login = await beginMcpOAuthGitHubLogin(db, csrf, { GITHUB_APP_ID: "1", GITHUB_APP_SLUG: "gpu-control",
      GITHUB_APP_PRIVATE_KEY: "configured", GITHUB_APP_CLIENT_ID: "github-client",
      GITHUB_APP_CLIENT_SECRET: "x".repeat(20), GITHUB_APP_OAUTH_CALLBACK_URL: `${origin}/github/oauth/callback` }, now);
    const githubUrl = new URL(login.authorization_url);
    const githubState = githubUrl.searchParams.get("state");
    assert.equal(githubUrl.searchParams.get("code_challenge_method"), "S256");

    db.sqlite.exec("INSERT INTO github_owner_identities VALUES ('owner-1','1234567',1)");
    const identityFetch = async () => new Response(JSON.stringify({ id: 1234567, login: "owner" }), { status: 200 });
    await assert.rejects(completeMcpOAuthGitHubLogin(db, githubState, "ghu_abcdefghijklmnop",
      identityFetch, now + 1, (ownerId) => ownerId === "owner-2"), /MCP_OAUTH_OWNER_NOT_ALLOWED/);
    const completed = await completeMcpOAuthGitHubLogin(db, githubState, "ghu_abcdefghijklmnop",
      identityFetch, now + 1, (ownerId) => ownerId === "owner-1");
    const authRedirect = new URL(completed.redirect_uri);
    assert.equal(authRedirect.searchParams.get("state"), "client-state");
    const code = authRedirect.searchParams.get("code");

    const tokenParams = new URLSearchParams({ grant_type: "authorization_code", client_id: client.client_id,
      code, redirect_uri: callback, code_verifier: verifier, resource });
    const tokenResponse = await exchangeMcpOAuthToken(db, tokenParams, origin, now + 2);
    assert.equal(tokenResponse.status, 200);
    const pair = await tokenResponse.json();
    const principal = await authenticateMcpAccessToken(db, pair.access_token, resource, now + 3);
    assert.equal(principal.owner_id, "owner-1");
    assert.deepEqual(principal.scopes, ["experiments:execute", "experiments:read"]);
    assert.equal(await authenticateMcpAccessToken(db, pair.access_token, "https://other.example/mcp", now + 3), null);
    assert.equal(await authenticateMcpAccessToken(db, pair.access_token, resource, now + 903), null);

    const replayCode = await exchangeMcpOAuthToken(db, tokenParams, origin, now + 4);
    assert.equal(replayCode.status, 400);
    const refreshParams = new URLSearchParams({ grant_type: "refresh_token", client_id: client.client_id,
      refresh_token: pair.refresh_token, resource });
    const rotatedResponse = await exchangeMcpOAuthToken(db, refreshParams, origin, now + 5);
    assert.equal(rotatedResponse.status, 200);
    const rotated = await rotatedResponse.json();
    assert.ok(await authenticateMcpAccessToken(db, rotated.access_token, resource, now + 6));

    const replayRefresh = await exchangeMcpOAuthToken(db, refreshParams, origin, now + 7);
    assert.equal(replayRefresh.status, 400);
    assert.equal(await authenticateMcpAccessToken(db, rotated.access_token, resource, now + 8), null);
  } finally { db.sqlite.close(); }
});

test("MCP OAuth rejects unregistered redirects, insecure remote redirects, duplicate parameters, and unlinked GitHub identities", async () => {
  const db = database();
  try {
    await assert.rejects(registerMcpOAuthClient(db, { client_name: "Bad", redirect_uris: ["http://example.com/callback"] }, "192.0.2.2", now),
      /MCP_OAUTH_CLIENT_METADATA_INVALID/);
    const client = await registerMcpOAuthClient(db, { client_name: "Example", redirect_uris: [callback] }, "192.0.2.2", now);
    const base = { response_type: "code", client_id: client.client_id, redirect_uri: callback, state: "state",
      code_challenge: await challenge(verifier), code_challenge_method: "S256", resource };
    await assert.rejects(createMcpOAuthConsent(db, { ...base, redirect_uri: "http://127.0.0.1:39281/other" }, origin,
      "192.0.2.2", now),
      /MCP_OAUTH_REDIRECT_URI_INVALID/);
    const consent = await createMcpOAuthConsent(db, base, origin, "192.0.2.2", now);
    const csrf = consent.csrf;
    const login = await beginMcpOAuthGitHubLogin(db, csrf, { GITHUB_APP_ID: "1", GITHUB_APP_SLUG: "gpu-control",
      GITHUB_APP_PRIVATE_KEY: "configured", GITHUB_APP_CLIENT_ID: "github-client",
      GITHUB_APP_CLIENT_SECRET: "x".repeat(20), GITHUB_APP_OAUTH_CALLBACK_URL: `${origin}/github/oauth/callback` }, now);
    await assert.rejects(completeMcpOAuthGitHubLogin(db, new URL(login.authorization_url).searchParams.get("state"),
      "ghu_abcdefghijklmnop", async () => new Response(JSON.stringify({ id: 7654321, login: "unlinked" }), { status: 200 }), now + 1),
    /MCP_OAUTH_OWNER_LINK_REQUIRED/);

    const duplicate = new URLSearchParams({ grant_type: "refresh_token", client_id: client.client_id,
      refresh_token: "gpc_rt_" + "a".repeat(43), resource });
    duplicate.append("resource", resource);
    assert.equal((await exchangeMcpOAuthToken(db, duplicate, origin, now)).status, 400);
  } finally { db.sqlite.close(); }
});

test("DCR expires only unused registrations and preserves pending consent and linked clients", async t => {
  const db = database({currentSchema:true});
  t.after(()=>db.sqlite.close());
  const metadata = {client_name:"Fresh",redirect_uris:[callback]};
  const register = (at) => registerMcpOAuthClient(db,metadata,"192.0.2.10",at);
  const expiry = now + 86400;
  const lookup = id => db.sqlite.prepare("SELECT unused_expires_at FROM mcp_oauth_clients WHERE client_id=?").get(id);
  const legacy = seedOAuthClient(db,"legacy");
  const unused = await register(now), pending = await register(now), authorized = await register(now);
  assert.equal(lookup(unused.client_id).unused_expires_at,expiry);
  db.sqlite.prepare("INSERT INTO github_owner_identities VALUES (?,?,?)").run("owner-1","1234567",now);
  await authorizeClientForLinkedOwner(db,authorized,now+1);
  assert.equal(lookup(authorized.client_id).unused_expires_at,null);
  await createConsent(db,pending.client_id,"before-expiry","192.0.2.11",expiry-2);
  await register(expiry);
  assert.equal(lookup(unused.client_id),undefined);
  assert.ok(lookup(pending.client_id));
  await assert.rejects(createConsent(db,pending.client_id,"after-expiry","192.0.2.12",expiry),
    /MCP_OAUTH_CLIENT_UNKNOWN/);
  await register(expiry + 601);
  assert.equal(lookup(pending.client_id),undefined);
  await register(expiry + 31 * 86400);
  assert.equal(lookup(legacy).unused_expires_at,null);
  assert.equal(lookup(authorized.client_id).unused_expires_at,null);
});

test("DCR collection cannot remove a client with a live code or token family", async t => {
  const db = database({currentSchema:true});
  t.after(()=>db.sqlite.close());
  const metadata = {client_name:"External",redirect_uris:[callback]};
  const register = at => registerMcpOAuthClient(db,metadata,"192.0.2.10",at);
  const {client_id:id} = await register(now);
  db.sqlite.prepare("INSERT INTO github_owner_identities VALUES (?,?,?)").run("owner-1","1234567",now);
  await authorizeClientForLinkedOwner(db,{client_id:id},now+1);
  // Simulate a stale marker during a mixed-version rollout. References win.
  db.sqlite.prepare("UPDATE mcp_oauth_clients SET unused_expires_at=? WHERE client_id=?").run(now+5,id);
  db.sqlite.exec("DELETE FROM mcp_oauth_authorization_requests");
  const retained = () => !!db.sqlite.prepare("SELECT 1 FROM mcp_oauth_clients WHERE client_id=?").get(id);
  await register(now+130);
  assert.ok(retained());
  db.sqlite.exec("DELETE FROM mcp_oauth_tokens");
  db.sqlite.prepare(`INSERT INTO mcp_oauth_authorization_codes
    (code_hash,client_id,owner_id,redirect_uri,code_challenge,scope,resource,created_at,expires_at)
    VALUES(?,?,?,?,?,?,?,?,?)`).run("b".repeat(64),id,"owner-1",callback,"c".repeat(43),"experiments:read",resource,now+131,now+180);
  db.sqlite.prepare("UPDATE mcp_oauth_clients SET unused_expires_at=? WHERE client_id=?").run(now+5,id);
  await register(now+140);
  assert.ok(retained());
  await register(now+180);
  assert.equal(retained(),false);
});

for (const [limit,temporary] of [[256,true],[1024,false]]) {
  test(`DCR atomically enforces the ${limit} client cap for concurrent requests`,async t=>{
    const db=database({currentSchema:true});
    t.after(()=>db.sqlite.close());
    const metadata={client_name:"Limit",redirect_uris:[callback]};
    const seed=db.sqlite.prepare(`INSERT INTO mcp_oauth_clients
      (client_id,client_name,redirect_uris_json,created_at,unused_expires_at) VALUES(?,'Bounded','[]',?,?)`);
    for(let i=1;i<limit;i++) seed.run("client-"+i,now,temporary?now+86400:null);
    const attempts=await Promise.allSettled(Array.from({length:12},(_,i)=>
      registerMcpOAuthClient(db,metadata,"192.0.2."+(i+1),now+1)));
    assert.equal(attempts.filter(x=>x.status==='fulfilled').length,1);
    assert.ok(attempts.filter(x=>x.status==='rejected').every(x=>/REGISTRATION_RATE_LIMITED/.test(x.reason.message)));
    const count=()=>db.sqlite.prepare("SELECT COUNT(*) n FROM mcp_oauth_clients").get().n;
    assert.equal(count(),limit);
    const rows=()=>db.sqlite.prepare("SELECT COUNT(*) n FROM mcp_oauth_registration_limits").get().n;
    const before=rows();
    await assert.rejects(registerMcpOAuthClient(db,metadata,"192.0.2.169",now+2),/REGISTRATION_RATE_LIMITED/);
    assert.equal(rows(),before);
    assert.equal(count(),limit);
  });
}

test("per-IP rejected DCR attempts do not consume the shared registration allowance", async () => {
  const db = database({ currentSchema: true });
  try {
    const metadata = { client_name: "Example", redirect_uris: [callback] };
    for (let attempt = 0; attempt < 10; attempt++) {
      await registerMcpOAuthClient(db, metadata, "192.0.2.80", now + attempt);
    }
    await assert.rejects(registerMcpOAuthClient(db, metadata, "192.0.2.80", now + 10),
      /MCP_OAUTH_REGISTRATION_RATE_LIMITED/);
    await registerMcpOAuthClient(db, metadata, "192.0.2.81", now + 11);

    const pacing = db.sqlite.prepare("SELECT next_at FROM mcp_oauth_registration_pacing").get();
    assert.equal(pacing.next_at, now + 11 * 480,
      "only successfully registered clients consume the global allowance");
  } finally { db.sqlite.close(); }
});

test("DCR replenishes without a date reset and repeated denials never extend the wait", async () => {
  const db = database({currentSchema:true});
  try {
    const add=(i,t)=>registerMcpOAuthClient(db,{client_name:"Example",redirect_uris:[callback]},`192.0.2.${i}`,t);
    const start = Math.max(now, Math.floor(Date.now()/1000)) + 1;
    for(let i=1;i<=20;i++) await add(i,start);
    const rejected=/MCP_OAUTH_REGISTRATION_RATE_LIMITED/;
    await assert.rejects(add(21,start+1),rejected);
    await assert.rejects(add(22,start+479),rejected);
    assert.equal(db.sqlite.prepare("SELECT count(*) AS n FROM mcp_oauth_registration_limits").get().n,20);
    const freed=await Promise.allSettled([add(21,start+480),add(22,start+480)]);
    assert.equal(freed.filter(x=>x.status==='fulfilled').length,1);
    await assert.rejects(add(23,start+959),rejected);
    await add(23,start+960);
    assert.equal(db.sqlite.prepare("SELECT count(*) AS n FROM mcp_oauth_clients").get().n,22);
  } finally { db.sqlite.close(); }
});

test("MCP OAuth revocation is client-bound and idempotent", async () => {
  const db = database();
  try {
    const client = await registerMcpOAuthClient(db, { client_name: "Example", redirect_uris: [callback] }, "192.0.2.3", now);
    const token = "gpc_at_" + "z".repeat(43);
    const hash = Buffer.from(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token))).toString("hex");
    db.sqlite.prepare(`INSERT INTO mcp_oauth_tokens VALUES (?, 'access', ?, 'owner-1', 'experiments:read', ?, ?, ?, ?, NULL, NULL, NULL)`)
      .run(hash, client.client_id, resource, "a".repeat(32), now, now + 100);
    await revokeMcpOAuthToken(db, new URLSearchParams({ token, client_id: "gpc_client_" + "a".repeat(32) }), now + 1);
    assert.ok(await authenticateMcpAccessToken(db, token, resource, now + 2));
    await revokeMcpOAuthToken(db, new URLSearchParams({ token, client_id: client.client_id }), now + 3);
    assert.equal(await authenticateMcpAccessToken(db, token, resource, now + 4), null);
  } finally { db.sqlite.close(); }
});
