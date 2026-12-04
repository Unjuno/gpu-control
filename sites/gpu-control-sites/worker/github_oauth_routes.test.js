import assert from "node:assert/strict";
import { generateKeyPairSync, randomBytes } from "node:crypto";
import test from "node:test";
import { createGithubOAuthRoutes } from "./github_oauth_routes.js";
import { createGithubInstallationUrl } from "./github_app_connection.js";
import {
  githubAppTestDatabase,
  githubAppTestEnvironment,
  githubAppMockResponse,
} from "./test-support/github_app_test_support.js";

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

test("GitHub setup accepts install and update callbacks for the existing all-repository installation", async () => {
  for (const setupAction of ["install", "update"]) {
    const db = githubAppTestDatabase();
    try {
      const now = Math.floor(Date.now() / 1000);
      const setupLink = await createGithubInstallationUrl(db, "site-owner",
        githubAppTestEnvironment.GITHUB_APP_SLUG, now);
      const state = new URL(setupLink.authorization_url).searchParams.get("state");
      const callbackRoutes = createGithubOAuthRoutes({ htmlPage, escapeHtml: String,
        fetchImpl: async (url) => {
          assert.equal(String(url), "https://api.github.com/app/installations/98765");
          return githubAppMockResponse({ id: 98765, account: { login: "Unjuno" },
            repository_selection: "all", permissions: { contents: "read", metadata: "read" },
            suspended_at: null });
        } });
      const response = await callbackRoutes.setup(new Request(
        `https://gpu-control.example/github/setup?installation_id=98765&setup_action=${setupAction}&state=${state}`),
      { ...githubAppTestEnvironment, DB: db });
      assert.equal(response.status, 302, `${setupAction} callback should start owner authorization`);
      assert.match(response.headers.get("location"), /^https:\/\/github\.com\/login\/oauth\/authorize\?/);
      assert.match(response.headers.get("set-cookie"), /__Host-gpu-control-oauth=/);
      const pending = await db.prepare("SELECT pending_installation_id FROM github_installation_states WHERE owner_id=?")
        .bind("site-owner").first();
      assert.equal(pending.pending_installation_id, "98765");
    } finally { db.close(); }
  }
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
