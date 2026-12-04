import assert from "node:assert/strict";
import { createVerify, createHash } from "node:crypto";
import test from "node:test";
import {
  githubAppTestEnvironment as env,
  githubAppTestTokens as testTokens,
  githubAppTestPrivateKey as privateKey,
  githubAppTestPublicKey as publicKey,
  githubAppTestPrivatePem as privatePem,
  githubAppTestDatabase as database,
  githubAppMockResponse as mockResponse,
} from "./test-support/github_app_test_support.js";
import {
  beginGithubInstallationOAuth,
  completeGithubInstallationOAuth,
  createGithubInstallationUrl,
  disconnectGithubApp,
  githubConnectionStatus,
} from "./github_app_connection.js";
import { exchangeGithubOAuthCode, GITHUB_APP_REPOSITORY_PERMISSIONS, githubAppOAuthClientSettings,
  githubAppOwnerConnectionConfigured, githubAppOAuthConfigured, githubAppSlug } from "./github_app_configuration.js";
import { createGithubAppJwt } from "./github_app_jwt.js";
import {
  createGithubInstallationToken,
  listGithubInstallationRepositories,
  verifyGithubInstallation,
} from "./github_app_installation_api.js";

test("GitHub App consumers receive only validated public OAuth settings", () => {
  assert.deepEqual(githubAppOAuthClientSettings(env), {
    clientId: env.GITHUB_APP_CLIENT_ID,
    callbackUrl: env.GITHUB_APP_OAUTH_CALLBACK_URL,
  });
  assert.equal(githubAppSlug(env), env.GITHUB_APP_SLUG);
  const projection = JSON.stringify(githubAppOAuthClientSettings(env));
  assert.equal(projection.includes(env.GITHUB_APP_CLIENT_SECRET), false);
  assert.equal(projection.includes(privatePem), false);
  assert.equal(projection.includes(env.GITHUB_APP_TOKEN_ENCRYPTION_KEY), false);
  assert.equal(githubAppOAuthClientSettings({ ...env, GITHUB_APP_CLIENT_SECRET: "short" }), null);
  assert.equal(githubAppSlug({ ...env, GITHUB_APP_SLUG: "INVALID_SLUG" }), null);
});

test("installation capacity is enforced before creating another setup intent", async () => {
  const db = database();
  try {
    for (let id = 1; id <= 20; id += 1) {
      await db.prepare(`INSERT INTO github_app_installations
        (owner_id, installation_id, account_login, repository_selection, connected_at,
         user_authorized_repositories_json) VALUES (?, ?, ?, 'all', ?, '[]')`)
        .bind("full-owner", String(id), `account-${id}`, id).run();
    }
    await assert.rejects(
      createGithubInstallationUrl(db, "full-owner", env.GITHUB_APP_SLUG, 1_800_000_000),
      { message: "GITHUB_INSTALLATION_LIMIT_REACHED" },
    );
    assert.equal((await db.prepare(`SELECT COUNT(*) AS count FROM github_installation_states
      WHERE owner_id=?`).bind("full-owner").first()).count, 0);
  } finally { db.close(); }
});

test("installation capacity is rechecked atomically when overlapping setup flows complete", async () => {
  const db = database();
  const owner = "site-owner";
  const now = 1_800_000_000;
  try {
    for (let id = 1; id < 20; id += 1) {
      await db.prepare(`INSERT INTO github_app_installations
        (owner_id, installation_id, account_login, repository_selection, connected_at,
         user_authorized_repositories_json) VALUES (?, ?, ?, 'all', ?, '[]')`)
        .bind(owner, String(id), `account-${id}`, id).run();
    }
    const pending = [];
    for (const id of ["20", "21"]) {
      const link = await createGithubInstallationUrl(db, owner, env.GITHUB_APP_SLUG, now);
      const state = new URL(link.authorization_url).searchParams.get("state");
      const authorization = await beginGithubInstallationOAuth(db, state, id, {
        id, account: { login: `account-${id}` }, repository_selection: "all", suspended_at: null,
        permissions: { contents: "read", metadata: "read" },
      }, env, now + 1);
      pending.push(new URL(authorization.authorization_url).searchParams.get("state"));
    }
    const fetchFor = (id) => async (url) => {
      const path = new URL(url).pathname;
      if (path === "/user") return mockResponse({ id: 7654321, login: "Unjuno" });
      if (path === `/user/installations/${id}/repositories`) return mockResponse({ total_count: 1,
        repositories: [{ id: 123, full_name: `account-${id}/repo`, owner: { login: `account-${id}` } }] });
      assert.equal(path, `/app/installations/${id}`);
      return mockResponse({ id, account: { login: `account-${id}` }, repository_selection: "all",
        suspended_at: null, permissions: { contents: "read", metadata: "read" } });
    };

    await completeGithubInstallationOAuth(env, db, pending[0], testTokens, fetchFor("20"), now + 2);
    await assert.rejects(completeGithubInstallationOAuth(
      env, db, pending[1], testTokens, fetchFor("21"), now + 3,
    ), { message: "GITHUB_INSTALLATION_LIMIT_REACHED" });

    assert.equal((await db.prepare(`SELECT COUNT(*) AS count FROM github_app_installations WHERE owner_id=?`)
      .bind(owner).first()).count, 20);
    const rejectedIntent = await db.prepare(`SELECT consumed_at, completion_nonce FROM github_installation_states
      WHERE pending_installation_id='21'`).first();
    assert.equal(rejectedIntent.consumed_at, null);
    assert.equal(rejectedIntent.completion_nonce, null);
    assert.equal((await db.prepare(`SELECT COUNT(*) AS count FROM github_owner_identities WHERE owner_id=?`)
      .bind(owner).first()).count, 1);
  } finally { db.close(); }
});


test("GitHub App JWT uses RS256 and a short bounded lifetime", async () => {
  const token = await createGithubAppJwt(env, 1_800_000_000);
  const [headerPart, payloadPart, signaturePart] = token.split(".");
  const decode = (part) => JSON.parse(Buffer.from(part.replaceAll("-", "+").replaceAll("_", "/"), "base64").toString());
  assert.deepEqual(decode(headerPart), { alg: "RS256", typ: "JWT" });
  assert.deepEqual(decode(payloadPart), { iss: "12345", iat: 1_799_999_940, exp: 1_800_000_540 });
  const verifier = createVerify("RSA-SHA256");
  verifier.update(`${headerPart}.${payloadPart}`);
  verifier.end();
  assert.equal(verifier.verify(publicKey, Buffer.from(signaturePart.replaceAll("-", "+").replaceAll("_", "/"), "base64")), true);
});


test("install callback requires user access to the exact installation before binding", async () => {
  const db = database();
  try {
    const intent = await createGithubInstallationUrl(db, "site-owner", env.GITHUB_APP_SLUG, 1_800_000_000);
    const state = new URL(intent.authorization_url).searchParams.get("state");
    const installation = { id: "98765",
      account: { login: "Unjuno" }, repository_selection: "all", suspended_at: null,
      permissions: { contents: "read", metadata: "read" } };
    const authorization = await beginGithubInstallationOAuth(db, state, "98765", installation, env, 1_800_000_030);
    const authorizationUrl = new URL(authorization.authorization_url);
    const oauthState = authorizationUrl.searchParams.get("state");
    const verifier = authorization.pkce_cookie.match(/__Host-gpu-control-oauth=[a-f0-9]{64}\.([A-Za-z0-9_-]{43})/)[1];
    assert.equal(authorizationUrl.searchParams.get("client_id"), env.GITHUB_APP_CLIENT_ID);
    assert.equal(authorizationUrl.searchParams.get("redirect_uri"), env.GITHUB_APP_OAUTH_CALLBACK_URL);
    assert.equal(authorizationUrl.searchParams.get("code_challenge_method"), "S256");
    assert.equal(authorizationUrl.searchParams.get("scope"), "offline_access");
    assert.equal(authorizationUrl.searchParams.get("code_challenge"),
      createHash("sha256").update(verifier).digest("base64url"));
    assert.match(authorization.pkce_cookie, /Secure; HttpOnly; SameSite=Lax/);
    assert.deepEqual(await githubConnectionStatus(db, "site-owner"), {
      connected: false, installation_count: 0, installations: [],
    });
    const linked = await completeGithubInstallationOAuth(env, db, oauthState, testTokens, async (url, init) => {
      const path = new URL(url).pathname;
      assert.equal(init.headers.authorization.startsWith("Bearer "), true);
      if (path === "/user") {
        assert.equal(init.headers.authorization, "Bearer ghu_aaaaaaaaaaaaaaaaaaaa");
      }
      if (String(url) === "https://api.github.com/user") return mockResponse({ id: 7654321, login: "Unjuno" });
      if (String(url) === "https://api.github.com/user/installations/98765/repositories?per_page=1") {
        return mockResponse({ total_count: 1, repositories: [{ id: 123, full_name: "Unjuno/repo",
          owner: { login: "Unjuno" } }] });
      }
      assert.equal(String(url), "https://api.github.com/app/installations/98765");
      return mockResponse({ id: "98765", account: { login: "Unjuno" }, repository_selection: "all",
        suspended_at: null, permissions: { contents: "read", metadata: "read" } });
    }, 1_800_000_031);
    assert.deepEqual(linked, { connected: true, account_login: "Unjuno", repository_selection: "all" });
    assert.deepEqual(JSON.parse(await db.prepare("SELECT user_authorized_repositories_json FROM github_app_installations WHERE owner_id=?")
      .bind("site-owner").first().then((row) => row.user_authorized_repositories_json)), []);
    assert.deepEqual(await githubConnectionStatus(db, "site-owner"), { connected: true, installation_count: 1,
      installations: [{ account_login: "Unjuno", repository_selection: "all", connected_at: 1_800_000_031 }],
      account_login: "Unjuno", repository_selection: "all", connected_at: 1_800_000_031 });
    assert.deepEqual({ ...(await db.prepare("SELECT github_user_id, verified_at FROM github_owner_identities WHERE owner_id=?")
      .bind("site-owner").first()) }, { github_user_id: "7654321", verified_at: 1_800_000_031 });
    await assert.rejects(completeGithubInstallationOAuth(env, db, oauthState, testTokens,
      async () => mockResponse({ total_count: 1, repositories: [{}] }), 1_800_000_031),
    { message: "GITHUB_INSTALLATION_STATE_REPLAYED" });
    await assert.rejects(disconnectGithubApp(db, "site-owner").then(async () =>
      completeGithubInstallationOAuth(env, db, oauthState, testTokens, async () => mockResponse({}),
        1_800_000_032)), { message: "GITHUB_INSTALLATION_STATE_REPLAYED" });
    await disconnectGithubApp(db, "site-owner");
    assert.deepEqual(await githubConnectionStatus(db, "site-owner"), {
      connected: false, installation_count: 0, installations: [],
    });
  } finally { db.close(); }
});

test("all-repository install callback does not bind identity without exact user installation access", async () => {
  const db = database();
  try {
    const intent = await createGithubInstallationUrl(db, "site-owner", env.GITHUB_APP_SLUG, 1_800_000_000);
    const state = new URL(intent.authorization_url).searchParams.get("state");
    const installation = { id: "98765", account: { login: "Unjuno" }, repository_selection: "all",
      suspended_at: null, permissions: { contents: "read", metadata: "read" } };
    const authorization = await beginGithubInstallationOAuth(db, state, "98765", installation, env, 1_800_000_030);
    const oauthState = new URL(authorization.authorization_url).searchParams.get("state");
    await assert.rejects(completeGithubInstallationOAuth(env, db, oauthState, testTokens, async (url) => {
      const path = new URL(url).pathname;
      if (path === "/user") return mockResponse({ id: 7654321, login: "Unjuno" });
      if (path === "/user/installations/98765/repositories") return mockResponse({ message: "Not Found" }, 404);
      return mockResponse({ id: "98765", account: { login: "Unjuno" }, repository_selection: "all",
        suspended_at: null, permissions: { contents: "read", metadata: "read" } });
    }, 1_800_000_031), { message: "GITHUB_USER_INSTALLATION_ACCESS_INVALID" });
    assert.equal((await db.prepare("SELECT COUNT(*) AS count FROM github_app_installations WHERE owner_id=?")
      .bind("site-owner").first()).count, 0);
    assert.equal((await db.prepare("SELECT COUNT(*) AS count FROM github_owner_identities WHERE owner_id=?")
      .bind("site-owner").first()).count, 0);
  } finally { db.close(); }
});


test("GitHub user-scope pagination stays below the bounded response size for 100 repositories", async () => {
  const db = database();
  const intent = await createGithubInstallationUrl(db, "site-owner", env.GITHUB_APP_SLUG, 1_800_000_000);
  const state = new URL(intent.authorization_url).searchParams.get("state");
  const authorization = await beginGithubInstallationOAuth(db, state, "98765", {
    id: "98765", account: { login: "Unjuno" }, repository_selection: "selected", suspended_at: null,
    permissions: { contents: "read", metadata: "read" },
  }, env, 1_800_000_001);
  const oauthState = new URL(authorization.authorization_url).searchParams.get("state");
  const requestedPages = [];
  const linked = await completeGithubInstallationOAuth(env, db, oauthState, testTokens, async (url) => {
    const value = new URL(url);
    if (value.pathname === "/user") return mockResponse({ id: 7654321, login: "Unjuno" });
    if (value.pathname === "/app/installations/98765") return mockResponse({ id: "98765",
      account: { login: "Unjuno" }, repository_selection: "selected", suspended_at: null,
      permissions: { contents: "read", metadata: "read" } });
    const page = Number(value.searchParams.get("page"));
    assert.equal(value.searchParams.get("per_page"), "25");
    requestedPages.push(page);
    const repositories = Array.from({ length: page <= 4 ? 25 : 0 }, (_, index) => ({
      id: (page - 1) * 25 + index + 1,
      full_name: `Unjuno/repository-${(page - 1) * 25 + index}`,
      description: "x".repeat(350),
    }));
    return mockResponse({ total_count: 100, repositories });
  }, 1_800_000_002);
  assert.equal(linked.connected, true);
  assert.deepEqual(requestedPages, [1, 2, 3, 4]);
  const stored = await db.prepare("SELECT user_authorized_repositories_json FROM github_app_installations WHERE owner_id=?")
    .bind("site-owner").first();
  assert.equal(JSON.parse(stored.user_authorized_repositories_json).length, 100);
  db.close();
});


test("a GitHub subject cannot be rebound to another Sites owner or silently switched", async () => {
  const db = database();
  try {
    await db.prepare(`INSERT INTO github_owner_identities (owner_id, github_user_id, verified_at)
      VALUES (?, ?, ?)` ).bind("first-owner", "7654321", 1_800_000_000).run();
    const link = async (owner, identityId, login) => {
      const intent = await createGithubInstallationUrl(db, owner, env.GITHUB_APP_SLUG, 1_800_000_000);
      const state = new URL(intent.authorization_url).searchParams.get("state");
      const authorization = await beginGithubInstallationOAuth(db, state, "98765", {
        id: "98765", account: { login: "Unjuno" }, repository_selection: "selected", suspended_at: null,
        permissions: { contents: "read", metadata: "read" },
      }, env, 1_800_000_001);
      const oauthState = new URL(authorization.authorization_url).searchParams.get("state");
      await completeGithubInstallationOAuth(env, db, oauthState, testTokens, async (url) => {
        if (String(url) === "https://api.github.com/user") return mockResponse({ id: identityId, login });
        if (String(url) === "https://api.github.com/app/installations/98765") return mockResponse({ id: "98765",
          account: { login: "Unjuno" }, repository_selection: "selected", suspended_at: null,
          permissions: { contents: "read", metadata: "read" } });
        return mockResponse({ total_count: 1, repositories: [{ id: 7, full_name: "Unjuno/model-as-a-paper" }] });
      }, 1_800_000_002);
    };
    await assert.rejects(link("second-owner", 7654321, "Unjuno"),
      { message: "GITHUB_IDENTITY_ALREADY_LINKED" });
    await assert.rejects(link("first-owner", 8765432, "OtherUser"),
      { message: "GITHUB_IDENTITY_CHANGE_REQUIRES_RELINK" });
    const identities = await db.prepare("SELECT owner_id, github_user_id FROM github_owner_identities").bind().all();
    assert.deepEqual(identities.results.map((row) => ({ ...row })),
      [{ owner_id: "first-owner", github_user_id: "7654321" }]);
  } finally { db.close(); }
});


test("installation may cover all or selected repositories, but must be unsuspended and contents-read only", async () => {
  const db = database();
  try {
    for (const installation of [
      { id: 4, account: { login: "Unjuno" }, repository_selection: "invalid", permissions: { contents: "read", metadata: "read" } },
      { id: 4, account: { login: "Unjuno" }, repository_selection: "selected", permissions: { contents: "write", metadata: "read" } },
      { id: 4, account: { login: "Unjuno" }, repository_selection: "selected", permissions: { contents: "read", metadata: "read", actions: "write" } },
      { id: 4, account: { login: "Unjuno" }, repository_selection: "selected", permissions: { contents: "read" }, suspended_at: "now" },
    ]) {
      const intent = await createGithubInstallationUrl(db, "site-owner", env.GITHUB_APP_SLUG, 1_800_000_000);
      const state = new URL(intent.authorization_url).searchParams.get("state");
      await assert.rejects(beginGithubInstallationOAuth(db, state, "4", installation, env, 1_800_000_001),
        { message: "GITHUB_INSTALLATION_SCOPE_INVALID" });
      assert.deepEqual(await githubConnectionStatus(db, "site-owner"), {
        connected: false, installation_count: 0, installations: [],
      });
    }
  } finally { db.close(); }
});


test("an unlinked GitHub user cannot bind the setup callback's installation ID", async () => {
  const db = database();
  try {
    const intent = await createGithubInstallationUrl(db, "site-owner", env.GITHUB_APP_SLUG, 1_800_000_000);
    const state = new URL(intent.authorization_url).searchParams.get("state");
    const authorization = await beginGithubInstallationOAuth(db, state, "98765", {
      id: "98765", account: { login: "Unjuno" }, repository_selection: "selected", suspended_at: null,
      permissions: { contents: "read", metadata: "read" },
    }, env, 1_800_000_010);
    const oauthState = new URL(authorization.authorization_url).searchParams.get("state");
    await assert.rejects(completeGithubInstallationOAuth(env, db, oauthState, testTokens,
      async () => mockResponse({ message: "Not Found" }, 404), 1_800_000_020),
    { message: "GITHUB_APP_API_FAILED" });
    assert.deepEqual(await githubConnectionStatus(db, "site-owner"), {
      connected: false, installation_count: 0, installations: [],
    });
    const rows = db.prepare("SELECT consumed_at, completion_nonce FROM github_installation_states WHERE owner_id=?")
      .bind("site-owner");
    const row = await rows.first();
    assert.equal(row.consumed_at, null);
    assert.equal(row.completion_nonce, null);
  } finally { db.close(); }
});


test("malformed GitHub subject identities never consume the setup intent", async () => {
  const db = database();
  try {
    const intent = await createGithubInstallationUrl(db, "site-owner", env.GITHUB_APP_SLUG, 1_800_000_000);
    const state = new URL(intent.authorization_url).searchParams.get("state");
    const authorization = await beginGithubInstallationOAuth(db, state, "98765", {
      id: "98765", account: { login: "Unjuno" }, repository_selection: "selected", suspended_at: null,
      permissions: { contents: "read", metadata: "read" },
    }, env, 1_800_000_010);
    const oauthState = new URL(authorization.authorization_url).searchParams.get("state");
    await assert.rejects(completeGithubInstallationOAuth(env, db, oauthState, testTokens,
      async () => mockResponse({ id: 0, login: "Unjuno" }), 1_800_000_020),
    { message: "GITHUB_USER_IDENTITY_INVALID" });
    const row = await db.prepare(`SELECT consumed_at, completion_nonce FROM github_installation_states
      WHERE owner_id=?`).bind("site-owner").first();
    assert.equal(row.consumed_at, null);
    assert.equal(row.completion_nonce, null);
    assert.equal((await db.prepare("SELECT COUNT(*) AS count FROM github_owner_identities").bind().first()).count, 0);
  } finally { db.close(); }
});


test("installation token is scoped to one repository and only Contents read", async () => {
  let request;
  const token = await createGithubInstallationToken(env, "98765", "Unjuno/model-as-a-paper", "123", {
    now: 1_800_000_000,
    fetchImpl: async (url, init) => {
      request = { url: String(url), init };
      return mockResponse({ token: "ghs-temporary-token", expires_at: new Date(Date.now() + 60_000).toISOString(),
        permissions: { contents: "read", metadata: "read" },
        repositories: [{ id: 123, full_name: "Unjuno/model-as-a-paper" }] });
    },
  });
  assert.equal(token.token, "ghs-temporary-token");
  assert.equal(request.url, "https://api.github.com/app/installations/98765/access_tokens");
  assert.deepEqual(JSON.parse(request.init.body), { repositories: ["model-as-a-paper"],
    permissions: GITHUB_APP_REPOSITORY_PERMISSIONS });
  assert.match(request.init.headers.authorization, /^Bearer [A-Za-z0-9_.-]+$/);
});

test("GitHub OAuth code exchange keeps the client secret server-side and returns expiring tokens for encrypted storage", async () => {
  assert.equal(githubAppOAuthConfigured(env), true);
  assert.equal(githubAppOwnerConnectionConfigured(env), true);
  assert.equal(githubAppOwnerConnectionConfigured({ ...env, GITHUB_APP_TOKEN_ENCRYPTION_KEY: "short" }), false);
  let request;
  const verifier = "a".repeat(43);
  const token = await exchangeGithubOAuthCode(env, "one-time-code", verifier, { fetchImpl: async (url, init) => {
    request = { url: String(url), init };
    return mockResponse({ access_token: testTokens.access_token, refresh_token: testTokens.refresh_token,
      expires_in: testTokens.access_expires_in, refresh_token_expires_in: testTokens.refresh_expires_in,
      token_type: "bearer", scope: "" });
  } });
  assert.deepEqual(token, testTokens);
  assert.equal(request.url, "https://github.com/login/oauth/access_token");
  const body = new URLSearchParams(request.init.body);
  assert.equal(body.get("client_secret"), env.GITHUB_APP_CLIENT_SECRET);
  assert.equal(body.get("redirect_uri"), env.GITHUB_APP_OAUTH_CALLBACK_URL);
  assert.equal(body.get("code_verifier"), verifier);
});

test("installation verification and repository listing never return app credentials", async () => {
  const responses = [
    { id: 98765, account: { login: "Unjuno" }, repository_selection: "all", suspended_at: null,
      permissions: { contents: "read", metadata: "read" } },
    { token: "ghs-list-token", expires_at: new Date(Date.now() + 60_000).toISOString(),
      permissions: { contents: "read", metadata: "read" } },
    { total_count: 1, repositories: [{ id: 7, full_name: "Unjuno/model-as-a-paper", private: false, default_branch: "main" }] },
  ];
  const seen = [];
  const fetchImpl = async (url, init) => {
    seen.push({ url: String(url), headers: { ...init.headers }, body: init.body });
    return mockResponse(responses.shift());
  };
  const installation = await verifyGithubInstallation(env, "98765", { now: 1_800_000_000, fetchImpl });
  const repositories = await listGithubInstallationRepositories(env, "98765", { now: 1_800_000_000, fetchImpl });
  assert.deepEqual(installation, { id: "98765", account: { login: "Unjuno" },
    repository_selection: "all", permissions: { contents: "read", metadata: "read" }, suspended_at: null });
  assert.deepEqual(repositories, [{ id: "7", repository: "unjuno/model-as-a-paper", private: false, default_branch: "main" }]);
  assert.equal(seen[0].url, "https://api.github.com/app/installations/98765");
  assert.equal(seen[2].url, "https://api.github.com/installation/repositories?per_page=25&page=1");
  assert.equal(JSON.stringify([installation, repositories]).includes("ghs-"), false);
});


test("installation repository listing keeps response pages bounded for large accounts", async () => {
  const seen = [];
  const repositories = Array.from({ length: 60 }, (_, index) => ({ id: index + 1,
    full_name: `Unjuno/repo-${index + 1}`, private: true, default_branch: "main",
    description: "d".repeat(350) }));
  const fetchImpl = async (url) => {
    const parsed = new URL(url);
    seen.push(parsed.toString());
    if (parsed.pathname.endsWith("/access_tokens")) return mockResponse({ token: "ghs-list-token",
      expires_at: new Date(Date.now() + 60_000).toISOString(),
      permissions: { contents: "read", metadata: "read" } });
    const page = Number(parsed.searchParams.get("page"));
    const start = (page - 1) * 25;
    return mockResponse({ total_count: repositories.length, repositories: repositories.slice(start, start + 25) });
  };
  const listed = await listGithubInstallationRepositories(env, "98765", { fetchImpl });
  assert.equal(listed.length, 60);
  assert.deepEqual(seen.slice(1).map((url) => new URL(url).search), [
    "?per_page=25&page=1", "?per_page=25&page=2", "?per_page=25&page=3",
  ]);
});
