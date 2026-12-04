import { sha256Bytes, sha256Hex as sha256 } from "./sha256.js";
import { encodeBase64Url } from "./base64url.js";
import { secureRandomBase64Url, secureRandomHex } from "./secure_random.js";
import { isValidOwnerId } from "./owner_identity.js";
import {
  isValidGithubInstallation,
  isValidGithubInstallationId,
  verifyGithubInstallation,
} from "./github_app_installation_api.js";
import { readGithubOAuthIdentity } from "./github_user_oauth.js";
import { listUserAccessibleInstallationRepositories, verifyUserAccessibleInstallation }
  from "./github_user_installation_access.js";
import { sealGithubUserToken } from "./github_user_token_vault.js";
import { GITHUB_APP_SETUP_GUIDE_URL, githubAppOAuthClientSettings } from "./github_app_configuration.js";
import { assertGithubInstallationCapacity, disconnectGithubInstallation, getOwnedGithubInstallations,
  persistGithubInstallationOAuthCompletion } from "./github_app_installation_store.js";
const INSTALL_STATE_TTL_SECONDS = 600;
function utf8(value) {
  return new TextEncoder().encode(value);
}

function validSlug(slug) {
  return typeof slug === "string" && /^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$/.test(slug);
}

async function pkceChallenge(verifier) {
  return encodeBase64Url(await sha256Bytes(utf8(verifier)));
}

export async function createGithubInstallationUrl(db, owner, appSlug, now = Math.floor(Date.now() / 1000)) {
  if (!isValidOwnerId(owner) || !validSlug(appSlug) || !Number.isSafeInteger(now)) {
    throw new Error("GITHUB_CONNECTION_INVALID");
  }
  await assertGithubInstallationCapacity(db, owner);
  const state = secureRandomHex(32);
  await db.prepare(`INSERT INTO github_installation_states
    (state_hash, owner_id, created_at, expires_at, consumed_at)
    VALUES (?, ?, ?, ?, NULL)`)
    .bind(await sha256(state), owner, now, now + INSTALL_STATE_TTL_SECONDS).run();
  const url = new URL(`https://github.com/apps/${appSlug}/installations/new`);
  url.searchParams.set("state", state);
  return { authorization_url: url.toString(), expires_at: now + INSTALL_STATE_TTL_SECONDS };
}

export async function beginGithubInstallationOAuth(db, state, installationId, installation,
  env, now = Math.floor(Date.now() / 1000)) {
  const oauth = githubAppOAuthClientSettings(env);
  if (typeof state !== "string" || !/^[a-f0-9]{64}$/.test(state) || !isValidGithubInstallationId(installationId) ||
      !oauth || !Number.isSafeInteger(now)) {
    throw new Error("GITHUB_CONNECTION_INVALID");
  }
  if (!isValidGithubInstallation(installation, installationId)) throw new Error("GITHUB_INSTALLATION_SCOPE_INVALID");
  const stateHash = await sha256(state);
  const oauthState = secureRandomHex(32);
  const verifier = secureRandomBase64Url(32);
  const claimed = await db.prepare(`UPDATE github_installation_states
    SET oauth_state_hash=?, pending_installation_id=?, pending_account_login=?
    WHERE state_hash=? AND consumed_at IS NULL AND expires_at>? AND oauth_state_hash IS NULL
    RETURNING owner_id`).bind(await sha256(oauthState), installationId, installation.account.login,
      stateHash, now).first();
  if (!claimed) throw new Error("GITHUB_INSTALLATION_STATE_REPLAYED");
  const url = new URL("https://github.com/login/oauth/authorize");
  url.searchParams.set("client_id", oauth.clientId);
  url.searchParams.set("redirect_uri", oauth.callbackUrl);
  url.searchParams.set("state", oauthState);
  url.searchParams.set("scope", "offline_access");
  url.searchParams.set("code_challenge", await pkceChallenge(verifier));
  url.searchParams.set("code_challenge_method", "S256");
  return { authorization_url: url.toString(),
    pkce_cookie: `__Host-gpu-control-oauth=${oauthState}.${verifier}; Max-Age=${INSTALL_STATE_TTL_SECONDS}; Path=/; Secure; HttpOnly; SameSite=Lax` };
}

export async function completeGithubInstallationOAuth(env, db, oauthState, tokens, fetchImpl = fetch,
  now = Math.floor(Date.now() / 1000)) {
  if (typeof oauthState !== "string" || !/^[a-f0-9]{64}$/.test(oauthState) ||
      !tokens || typeof tokens.access_token !== "string" || !/^ghu_[A-Za-z0-9_]{16,508}$/.test(tokens.access_token) ||
      typeof tokens.refresh_token !== "string" || !/^ghr_[A-Za-z0-9_]{16,508}$/.test(tokens.refresh_token) ||
      !Number.isSafeInteger(tokens.access_expires_in) || tokens.access_expires_in < 60 || tokens.access_expires_in > 28_800 ||
      !Number.isSafeInteger(tokens.refresh_expires_in) || tokens.refresh_expires_in < 60 ||
      tokens.refresh_expires_in > 15_897_600 ||
      !Number.isSafeInteger(now)) throw new Error("GITHUB_CONNECTION_INVALID");
  const stateHash = await sha256(oauthState);
  const intent = await db.prepare(`SELECT owner_id, pending_installation_id, pending_account_login,
      expires_at, consumed_at FROM github_installation_states WHERE oauth_state_hash=?`)
    .bind(stateHash).first();
  if (!intent || intent.expires_at <= now) throw new Error("GITHUB_INSTALLATION_STATE_EXPIRED");
  if (intent.consumed_at !== null) throw new Error("GITHUB_INSTALLATION_STATE_REPLAYED");
  if (!isValidGithubInstallationId(intent.pending_installation_id)) throw new Error("GITHUB_USER_INSTALLATION_ACCESS_INVALID");
  const identity = await readGithubOAuthIdentity(tokens.access_token, fetchImpl);
  const installation = await verifyGithubInstallation(env, intent.pending_installation_id, { fetchImpl });
  // Bind the OAuth identity only after it proves access to this exact App
  // installation. All-repository installs use a one-item repository probe so
  // connection does not enumerate or persist the full account repository set.
  const authorizedRepositories = installation.repository_selection === "selected"
    ? await listUserAccessibleInstallationRepositories(intent.pending_installation_id, tokens.access_token, fetchImpl)
    : await verifyUserAccessibleInstallation(intent.pending_installation_id, installation.account.login,
      tokens.access_token, fetchImpl).then(() => []);
  const owner = intent.owner_id;
  const accessToken = await sealGithubUserToken(env, owner, identity.id, "access", tokens.access_token);
  const refreshToken = await sealGithubUserToken(env, owner, identity.id, "refresh", tokens.refresh_token);
  const consumedAt = now;
  const completionNonce = secureRandomHex(32);
  await persistGithubInstallationOAuthCompletion(db, {
    consumedAt, completionNonce, stateHash, installationId: intent.pending_installation_id,
    owner, now, githubUserId: identity.id, accessToken, refreshToken,
    accessTokenExpiresAt: now + tokens.access_expires_in,
    refreshTokenExpiresAt: now + tokens.refresh_expires_in,
    repositorySelection: installation.repository_selection, authorizedRepositories,
  });
  return { connected: true, account_login: intent.pending_account_login,
    repository_selection: installation.repository_selection };
}

export async function githubConnectionStatus(db, owner) {
  if (!isValidOwnerId(owner)) throw new Error("GITHUB_CONNECTION_INVALID");
  const installations = await getOwnedGithubInstallations(db, owner);
  return { connected: installations.length > 0, installation_count: installations.length,
    installations: installations.map(({ account_login, repository_selection, connected_at }) =>
      ({ account_login, repository_selection, connected_at })),
    ...(installations.length === 1 ? { account_login: installations[0].account_login,
      repository_selection: installations[0].repository_selection, connected_at: installations[0].connected_at } : {}) };
}

export async function disconnectGithubApp(db, owner) {
  if (!isValidOwnerId(owner)) throw new Error("GITHUB_CONNECTION_INVALID");
  await disconnectGithubInstallation(db, owner);
  return { connected: false, disconnected: true };
}
