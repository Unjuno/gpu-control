import { generateKeyPairSync, randomBytes } from "node:crypto";
import { createMigratedSitesDatabase } from "../../test-support/migrated_sites_database.js";
import {
  beginGithubInstallationOAuth,
  completeGithubInstallationOAuth,
  createGithubInstallationUrl,
} from "../github_app_connection.js";

const { privateKey, publicKey } = generateKeyPairSync("rsa", { modulusLength: 2048 });
export const githubAppTestPrivateKey = privateKey;
export const githubAppTestPublicKey = publicKey;
export const githubAppTestPrivatePem = privateKey.export({ type: "pkcs8", format: "pem" });
export const githubAppTestEnvironment = {
  GITHUB_APP_ID: "12345",
  GITHUB_APP_SLUG: "gpu-control-source",
  GITHUB_APP_PRIVATE_KEY: githubAppTestPrivatePem,
  GITHUB_APP_CLIENT_ID: "Iv1.client-id",
  GITHUB_APP_CLIENT_SECRET: "github-app-client-secret-for-tests",
  GITHUB_APP_TOKEN_ENCRYPTION_KEY: randomBytes(32).toString("base64url"),
  GITHUB_APP_OAUTH_CALLBACK_URL: "https://gpu-control.example/github/oauth/callback",
};
export const githubAppTestTokens = {
  access_token: "ghu_aaaaaaaaaaaaaaaaaaaa",
  refresh_token: "ghr_bbbbbbbbbbbbbbbbbbbb",
  access_expires_in: 28_800,
  refresh_expires_in: 15_897_600,
};

export function githubAppTestDatabase() {
  const migrated = createMigratedSitesDatabase();
  return { ...migrated, ...migrated.DB };
}

export function githubAppMockResponse(value, status = 200) {
  return new Response(JSON.stringify(value), { status, headers: { "content-type": "application/json" } });
}

export async function seedGithubAppTestConnection(db, owner = "site-owner", repositories = [
  { id: "7", repository: "unjuno/model-as-a-paper" },
], now = 2_000_000_000, selection = "all", installationId = "98765", accountLogin = "Unjuno") {
  const intent = await createGithubInstallationUrl(db, owner, githubAppTestEnvironment.GITHUB_APP_SLUG, now);
  const state = new URL(intent.authorization_url).searchParams.get("state");
  const authorization = await beginGithubInstallationOAuth(db, state, installationId, {
    id: installationId,
    account: { login: accountLogin },
    repository_selection: selection,
    suspended_at: null,
    permissions: { contents: "read", metadata: "read" },
  }, githubAppTestEnvironment, now + 1);
  const oauthState = new URL(authorization.authorization_url).searchParams.get("state");
  const linked = await completeGithubInstallationOAuth(
    githubAppTestEnvironment,
    db,
    oauthState,
    githubAppTestTokens,
    async (url) => {
      const path = new URL(url).pathname;
      if (path === "/user") return githubAppMockResponse({ id: 7654321, login: "Unjuno" });
      if (path === `/user/installations/${installationId}/repositories`) return githubAppMockResponse({
        total_count: repositories.length,
        repositories: repositories.slice(0, 1).map((item) => ({ id: Number(item.id), full_name: item.repository,
          owner: { login: item.repository.split("/", 1)[0] } })),
      });
      if (path === `/app/installations/${installationId}`) return githubAppMockResponse({
        id: installationId,
        account: { login: accountLogin },
        repository_selection: selection,
        suspended_at: null,
        permissions: { contents: "read", metadata: "read" },
      });
      return githubAppMockResponse({
        total_count: repositories.length,
        repositories: repositories.map((item) => ({ id: Number(item.id), full_name: item.repository })),
      });
    },
    now + 2,
  );
  if (!linked.connected) throw new Error("GITHUB_TEST_CONNECTION_SETUP_FAILED");
}
