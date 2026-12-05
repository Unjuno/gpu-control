import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

/** Verify ownership boundaries across GitHub App, OAuth, and repository identity. */
export function checkWorkerGithubArchitecture({ workerRoot, workerFiles }) {
  const oauthTokenProtocol = readFileSync(join(workerRoot, "mcp_oauth.js"), "utf8");
  assert.doesNotMatch(oauthTokenProtocol, /(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+mcp_oauth_(?:clients|registration_limits)\b/i,
    "MCP OAuth public client registration persistence must stay in mcp_oauth_client_registry.js");
  const userInstallationAccessBoundary = join(workerRoot, "github_user_installation_access.js");
  const duplicateUserInstallationListings = workerFiles.filter((file) => file !== userInstallationAccessBoundary &&
    readFileSync(file, "utf8").includes("/user/installations/"));
  assert.deepEqual(duplicateUserInstallationListings, [],
    "GitHub user installation repository pagination and validation must stay in github_user_installation_access.js");

  const githubConnection = readFileSync(join(workerRoot, "github_app_connection.js"), "utf8");
  const githubRepositoryAccess = readFileSync(join(workerRoot, "github_app_repository_access.js"), "utf8");
  const githubAppConfiguration = readFileSync(join(workerRoot, "github_app_configuration.js"), "utf8");
  const githubInstallationStore = readFileSync(join(workerRoot, "github_app_installation_store.js"), "utf8");
  assert.doesNotMatch(githubConnection, /\bexport\s*\{[^}]+\}\s*from\s*["']\.\//,
    "GitHub App connection orchestration must not re-export lower-level GitHub capabilities");
  assert.doesNotMatch(githubConnection, /\bexport\s*\{\s*(?:githubAppTokenStorageConfigured|readGithubOAuthIdentity|createGithubAppJwt|createGithubInstallationToken|listGithubInstallationRepositories|verifyGithubInstallation)\s*\}/,
    "GitHub App connection orchestration must not expose lower-level capability aliases");
  assert.doesNotMatch(githubConnection,
    /(?:export\s+)?(?:async\s+)?function\s+(?:createOwnedRepositoryReadToken|listOwnedGithubRepositories|listOwnedGithubRepositoryAccess|getVerifiedOwnedGithubUserToken|currentGithubUserToken|readAuthorizedRepositorySnapshot)\b/,
    "GitHub repository authorization and scoped source-token minting must stay in github_app_repository_access.js");
  assert.doesNotMatch(githubConnection,
    /(?:export\s+)?function\s+(?:githubAppConfigured|githubAppOAuthConfigured|githubAppOAuthClientSettings|githubAppSlug|githubAppOwnerConnectionConfigured|exchangeGithubOAuthCode|getOwnedGithubInstallations)\b/,
    "GitHub App configuration and installation-record reads must stay in their domain owners");
  assert.doesNotMatch(githubConnection, /SELECT\s+COUNT\(\*\)\s+AS\s+count\s+FROM\s+github_app_installations/i,
    "GitHub App installation capacity reads must stay in github_app_installation_store.js");
  assert.match(githubRepositoryAccess,
    /export\s+async\s+function\s+createOwnedRepositoryReadToken[\s\S]*?createGithubInstallationToken/,
    "GitHub repository source access must own exact-repository token minting");
  assert.match(githubConnection, /from ["']\.\/github_app_configuration\.js["']/,
    "GitHub App connection lifecycle must consume the configuration owner");
  assert.match(githubConnection, /from ["']\.\/github_app_installation_store\.js["']/,
    "GitHub App connection lifecycle must consume the installation-record owner");
  assert.match(githubRepositoryAccess, /from ["']\.\/github_app_configuration\.js["']/,
    "GitHub repository authorization must consume the shared configuration owner");
  assert.match(githubRepositoryAccess, /from ["']\.\/github_app_installation_store\.js["']/,
    "GitHub repository authorization must consume the installation-record owner");
  assert.doesNotMatch(githubConnection, /from ["']\.\/github_app_repository_access\.js["']/,
    "GitHub App connection lifecycle must not depend upward on repository source access");
  assert.match(githubAppConfiguration, /githubAppJwtConfigured[\s\S]*githubUserOAuthConfigured[\s\S]*githubTokenStorageConfigured/,
    "GitHub App readiness must compose the App, OAuth, and credential-storage owners in one configuration module");
  assert.match(githubInstallationStore,
    /MAX_GITHUB_INSTALLATIONS_PER_OWNER\s*=\s*20[\s\S]*assertGithubInstallationCapacity[\s\S]*getOwnedGithubInstallations/,
    "GitHub installation capacity policy and persistence reads must share one module");

  for (const [name, symbol] of [
    ["mcp_tool_dispatch.js", "createOwnedRepositoryReadToken"],
    ["github_tools.js", "listOwnedGithubRepositories"],
  ]) {
    const source = readFileSync(join(workerRoot, name), "utf8");
    assert.match(source, new RegExp(`import\\s*\\{[^}]*\\b${symbol}\\b[^}]*\\}\\s*from ["']\\./github_app_repository_access\\.js["']`),
      `${name} must import ${symbol} from the GitHub repository access owner`);
  }
  for (const [name, symbol, owner] of [
    ["github_tools.js", "githubAppConfigured", "github_app_configuration.js"],
    ["owner_training_capabilities.js", "githubAppOwnerConnectionConfigured", "github_app_configuration.js"],
    ["mcp_oauth.js", "githubAppOAuthClientSettings", "github_app_configuration.js"],
    ["github_oauth_routes.js", "exchangeGithubOAuthCode", "github_app_configuration.js"],
    ["github_app_connection.js", "githubAppOAuthClientSettings", "github_app_configuration.js"],
    ["github_tools.js", "getOwnedGithubInstallations", "github_app_installation_store.js"],
    ["owner_training_capabilities.js", "getOwnedGithubInstallations", "github_app_installation_store.js"],
    ["github_app_connection.js", "getOwnedGithubInstallations", "github_app_installation_store.js"],
    ["github_app_connection.js", "assertGithubInstallationCapacity", "github_app_installation_store.js"],
    ["github_app_repository_access.js", "getOwnedGithubInstallations", "github_app_installation_store.js"],
  ]) {
    const source = readFileSync(join(workerRoot, name), "utf8");
    assert.match(source, new RegExp(`import\\s*\\{[^}]*\\b${symbol}\\b[^}]*\\}\\s*from ["']\\./${owner.replaceAll(".", "\\.")}['"]`),
      `${name} must import ${symbol} from its owning module ${owner}`);
  }
  const githubOAuthRoutes = readFileSync(join(workerRoot, "github_oauth_routes.js"), "utf8");
  assert.match(githubOAuthRoutes, /verifyGithubInstallation[\s\S]*from ["']\.\/github_app_installation_api\.js["']/,
    "GitHub OAuth routes must use the installation API owner directly");
  assert.match(githubOAuthRoutes, /githubTokenStorageConfigured[\s\S]*from ["']\.\/github_user_token_vault\.js["']/,
    "GitHub OAuth routes must use the token-vault configuration owner directly");
  const mcpOAuth = readFileSync(join(workerRoot, "mcp_oauth.js"), "utf8");
  assert.match(mcpOAuth, /readGithubOAuthIdentity[\s\S]*from ["']\.\/github_user_oauth\.js["']/,
    "MCP OAuth must use the GitHub user OAuth identity owner directly");

  const githubRepositoryIdentity = join(workerRoot, "github_repository_identity.js");
  const consumers = new Map([
    ["training_source.js", /parseGithubRepositoryIdentity/],
    ["github_user_installation_access.js", /isValidGithubOwnerLogin[\s\S]*isValidGithubRepositoryName[\s\S]*isValidGithubRepositoryFullName/],
    ["github_user_oauth.js", /parseGithubRepositoryApiPath/],
    ["github_app_installation_api.js", /isValidGithubOwnerLogin[\s\S]*isValidGithubRepositoryFullName[\s\S]*parseGithubRepositoryIdentity/],
    ["github_app_repository_access.js", /isValidGithubRepositoryFullName/],
  ]);
  assert.ok(workerFiles.includes(githubRepositoryIdentity),
    "GitHub repository identity syntax must remain reachable through its dedicated owner");
  for (const [name, helper] of consumers) {
    const source = readFileSync(join(workerRoot, name), "utf8");
    assert.match(source, /from ["']\.\/github_repository_identity\.js["']/,
      `${name} must depend on github_repository_identity.js`);
    assert.match(source, helper, `${name} must use its shared GitHub repository identity helper`);
  }
  const duplicateIdentityRules = workerFiles.filter((file) => file !== githubRepositoryIdentity &&
    ["A-Za-z0-9-]{0,38}[A-Za-z0-9]", "A-Za-z0-9-]{0,37}[A-Za-z0-9]",
      "A-Za-z0-9_.-]{1,100}", "A-Za-z0-9-]+\\/[A-Za-z0-9_.-]+"].some((fragment) =>
      readFileSync(file, "utf8").includes(fragment)));
  assert.deepEqual(duplicateIdentityRules, [],
    "GitHub owner, repository-name, and full-name syntax must not be reimplemented outside github_repository_identity.js");
}
