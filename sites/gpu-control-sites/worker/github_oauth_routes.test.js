import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { generateKeyPairSync, randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import test from "node:test";
import { createGithubOAuthRoutes } from "./github_oauth_routes.js";
import { createGithubInstallationUrl } from "./github_app_connection.js";

const { privateKey } = generateKeyPairSync("rsa", { modulusLength: 2048 });
const privatePem = privateKey.export({ type: "pkcs8", format: "pem" });
const env = {
  DB: { prepare() { return { bind() { return { first: async () => null }; } }; } },
  GITHUB_APP_ID: "12345",
  GITHUB_APP_SLUG: "gpu-control-source",
  GITHUB_APP_PRIVATE_KEY: privatePem,
  GITHUB_APP_CLIENT_ID: "Iv1.client-id",
  GITHUB_APP_CLIENT_SECRET: "github-app-client-secret-for-tests",
  GITHUB_APP_TOKEN_ENCRYPTION_KEY: randomBytes(32).toString("base64url"),
  GITHUB_APP_OAUTH_CALLBACK_URL: "https://gpu-control.example/github/oauth/callback",
};

function htmlPage(title, _content, status = 200) {
  return new Response(title, { status, headers: { "content-type": "text/html", "cache-control": "no-store" } });
}

const routes = createGithubOAuthRoutes({ htmlPage, escapeHtml: (value) => String(value) });

test("GitHub OAuth setup accepts only GET", async () => {
  const response = await routes.setup(new Request("https://gpu-control.example/github/setup", { method: "POST" }), {});
  assert.equal(response.status, 405);
});

test("invalid setup state cannot trigger an authenticated GitHub API request", async () => {
  let calls = 0;
  const isolated = createGithubOAuthRoutes({ htmlPage, escapeHtml: String,
    fetchImpl: async () => { calls++; throw new Error('unexpected GitHub call'); } });
  const response = await isolated.setup(new Request(`https://gpu-control.example/github/setup?installation_id=98765&setup_action=update&state=${'a'.repeat(64)}`), env);
  assert.equal(response.status, 400);
  assert.equal(calls, 0);
});

test("GitHub setup accepts an update callback for an all-repository installation", async () => {
  const sqlite = new DatabaseSync(":memory:");
  for (const migration of ["0030_github_app_connections.sql", "0033_github_installation_user_authorization.sql",
    "0035_github_owner_identity.sql", "0041_github_user_repository_scope.sql",
    "0042_github_live_user_authorization.sql"]) {
    sqlite.exec(readFileSync(new URL(`../drizzle/${migration}`, import.meta.url), "utf8"));
  }
  sqlite.exec(readFileSync(new URL("../drizzle/0048_github_installation_authorization_mode.sql", import.meta.url), "utf8"));
  const db = {
    prepare(sql) {
      return { bind(...values) {
        const statement = sqlite.prepare(sql);
        return { run: async () => statement.run(...values), first: async () => statement.get(...values) };
      } };
    },
  };
  try {
    const setup = await createGithubInstallationUrl(db, "site-owner", env.GITHUB_APP_SLUG);
    const state = new URL(setup.authorization_url).searchParams.get("state");
    let githubCalls = 0;
    const routes = createGithubOAuthRoutes({ htmlPage, escapeHtml: String, fetchImpl: async (url) => {
      githubCalls++;
      assert.equal(String(url), "https://api.github.com/app/installations/98765");
      return new Response(JSON.stringify({ id: 98765, account: { login: "Unjuno" },
        repository_selection: "all", permissions: { contents: "read", metadata: "read" }, suspended_at: null }),
      { status: 200, headers: { "content-type": "application/json" } });
    } });
    const response = await routes.setup(new Request(`https://gpu-control.example/github/setup?installation_id=98765&setup_action=update&state=${state}`),
      { ...env, DB: db });
    assert.equal(response.status, 302);
    assert.match(response.headers.get("location"), /^https:\/\/github\.com\/login\/oauth\/authorize\?/);
    assert.match(response.headers.get("set-cookie"), /__Host-gpu-control-oauth=/);
    const stateRow = sqlite.prepare("SELECT pending_installation_id FROM github_installation_states WHERE owner_id=?")
      .get("site-owner");
    assert.equal(stateRow.pending_installation_id, "98765");
    const replay = await routes.setup(new Request(`https://gpu-control.example/github/setup?installation_id=98765&setup_action=update&state=${state}`),
      { ...env, DB: db });
    assert.equal(replay.status, 400);
    assert.equal(githubCalls, 1);
  } finally { sqlite.close(); }
});

test("existing installation OAuth start redirects to GitHub without opening installation settings", async () => {
  const sqlite = new DatabaseSync(":memory:");
  for (const migration of ["0030_github_app_connections.sql", "0033_github_installation_user_authorization.sql",
    "0035_github_owner_identity.sql", "0041_github_user_repository_scope.sql",
    "0042_github_live_user_authorization.sql"]) {
    sqlite.exec(readFileSync(new URL(`../drizzle/${migration}`, import.meta.url), "utf8"));
  }
  sqlite.exec(readFileSync(new URL("../drizzle/0048_github_installation_authorization_mode.sql", import.meta.url), "utf8"));
  const db = {
    prepare(sql) { return { bind(...values) {
      const statement = sqlite.prepare(sql);
      return { run: async () => statement.run(...values), first: async () => statement.get(...values) };
    } }; },
  };
  try {
    const link = await createGithubInstallationUrl(db, "site-owner", env.GITHUB_APP_SLUG);
    const state = new URL(link.authorization_url).searchParams.get("state");
    const response = await routes.start(new Request(`https://gpu-control.example/github/oauth/start?state=${state}`),
      { ...env, DB: db });
    assert.equal(response.status, 302);
    assert.match(response.headers.get("location"), /^https:\/\/github\.com\/login\/oauth\/authorize\?/);
    assert.match(response.headers.get("set-cookie"), /__Host-gpu-control-oauth=/);
    const row = sqlite.prepare("SELECT pending_installation_id, oauth_state_hash FROM github_installation_states WHERE owner_id=?")
      .get("site-owner");
    assert.equal(row.pending_installation_id, null);
    assert.match(row.oauth_state_hash, /^[a-f0-9]{64}$/);
  } finally { sqlite.close(); }
});

test("invalid GitHub callback state is rejected and clears the one-time cookie", async () => {
  const response = await routes.callback(new Request("https://gpu-control.example/github/oauth/callback?state=invalid&code=ignored", {
    headers: { cookie: "__Host-gpu-control-oauth=invalid.verifier" },
  }), env);
  assert.equal(response.status, 400);
  assert.match(response.headers.get("set-cookie") || "", /__Host-gpu-control-oauth=; Max-Age=0/);
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.equal(response.headers.get("referrer-policy"), "no-referrer");
});
