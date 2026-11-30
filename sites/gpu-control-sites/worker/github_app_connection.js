import { sha256Bytes, sha256Hex as sha256 } from "./sha256.js";
import { encodeBase64Url } from "./base64url.js";
import { secureRandomBase64Url, secureRandomHex } from "./secure_random.js";
import { isValidOwnerId } from "./owner_identity.js";
import { githubAppJwtConfigured, githubAppSlug as configuredGithubAppSlug } from "./github_app_jwt.js";
import {
  createGithubInstallationToken,
  isValidGithubInstallation,
  isValidGithubInstallationId,
  listGithubInstallationRepositories,
} from "./github_app_installation_api.js";
import {
  exchangeGithubOAuthCode as exchangeGithubUserOAuthCode,
  githubApiWithUserToken,
  githubUserOAuthClientSettings,
  githubUserOAuthConfigured,
  readGithubOAuthIdentity,
  refreshGithubOAuthToken,
} from "./github_user_oauth.js";
import {
  githubTokenStorageConfigured as githubAppTokenStorageConfigured,
  openGithubUserToken,
  sealGithubUserToken,
} from "./github_user_token_vault.js";
export { githubAppTokenStorageConfigured };
export { readGithubOAuthIdentity };
export { createGithubAppJwt } from "./github_app_jwt.js";
export {
  createGithubInstallationToken,
  listGithubInstallationRepositories,
  verifyGithubInstallation,
} from "./github_app_installation_api.js";

const INSTALL_STATE_TTL_SECONDS = 600;
export const GITHUB_APP_SETUP_GUIDE_URL =
  "https://github.com/Unjuno/gpu-control/blob/main/docs/CHATGPT_SETUP.md#connecting-an-owner-selected-github-repository";

function utf8(value) {
  return new TextEncoder().encode(value);
}

function validSlug(slug) {
  return typeof slug === "string" && /^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$/.test(slug);
}

export function githubAppConfigured(env) {
  return githubAppJwtConfigured(env);
}

export function githubAppOAuthConfigured(env) {
  return githubAppConfigured(env) && githubUserOAuthConfigured(env);
}

/** Return only the public values needed to start or verify the OAuth redirect. */
export function githubAppOAuthClientSettings(env) {
  if (!githubAppOAuthConfigured(env)) return null;
  return githubUserOAuthClientSettings(env);
}

/** Return the public app slug only after the full app identity is valid. */
export function githubAppSlug(env) {
  return configuredGithubAppSlug(env);
}

export function githubAppOwnerConnectionConfigured(env) {
  return githubAppOAuthConfigured(env) && githubAppTokenStorageConfigured(env);
}

export async function exchangeGithubOAuthCode(env, code, codeVerifier, options = {}) {
  if (!githubAppOAuthConfigured(env)) throw new Error("GITHUB_USER_AUTHORIZATION_INVALID");
  return exchangeGithubUserOAuthCode(env, code, codeVerifier, options);
}

async function pkceChallenge(verifier) {
  return encodeBase64Url(await sha256Bytes(utf8(verifier)));
}

export async function createGithubInstallationUrl(db, owner, appSlug, now = Math.floor(Date.now() / 1000)) {
  if (!isValidOwnerId(owner) || !validSlug(appSlug) || !Number.isSafeInteger(now)) {
    throw new Error("GITHUB_CONNECTION_INVALID");
  }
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

async function currentGithubUserToken(env, db, owner, connection, githubUserId, options = {}) {
  const now = options.now ?? Math.floor(Date.now() / 1000);
  if (connection.access_token_expires_at > now + 60) {
    return openGithubUserToken(env, owner, githubUserId, "access", connection);
  }
  if (connection.refresh_token_expires_at <= now) throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED");
  const fetchImpl = options.fetchImpl || fetch;
  let refreshToken;
  try { refreshToken = await openGithubUserToken(env, owner, githubUserId, "refresh", connection); }
  catch { throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED"); }
  let refreshed;
  try { refreshed = await refreshGithubOAuthToken(env, refreshToken, fetchImpl); }
  catch {
    // Another simultaneous request may have rotated the one-time refresh token.
    const latest = await getOwnedGithubInstallation(db, owner);
    if (latest?.access_token_expires_at > now + 60) {
      return openGithubUserToken(env, owner, githubUserId, "access", latest);
    }
    throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED");
  }
  const access = await sealGithubUserToken(env, owner, githubUserId, "access", refreshed.access_token);
  const refresh = await sealGithubUserToken(env, owner, githubUserId, "refresh", refreshed.refresh_token);
  const updated = await db.prepare(`UPDATE github_app_installations SET
    access_token_ciphertext=?, access_token_iv=?, refresh_token_ciphertext=?, refresh_token_iv=?,
    access_token_expires_at=?, refresh_token_expires_at=?
    WHERE owner_id=? AND installation_id=?`).bind(access.ciphertext, access.iv, refresh.ciphertext,
      refresh.iv, now + refreshed.expires_in, now + refreshed.refresh_token_expires_in,
      owner, connection.installation_id).run();
  if ((updated?.meta?.changes ?? updated?.changes ?? 0) !== 1) throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED");
  return refreshed.access_token;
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
  const authorizedRepositories = [];
  let totalCount = null;
  const pageSize = 25;
  for (let page = 1; page <= 20; page += 1) {
    const access = await githubApiWithUserToken(
      `/user/installations/${intent.pending_installation_id}/repositories?per_page=${pageSize}&page=${page}`,
      tokens.access_token, fetchImpl);
    if (!Number.isSafeInteger(access.total_count) || access.total_count < 0 || access.total_count > 500 ||
        !Array.isArray(access.repositories) || access.repositories.length > pageSize ||
        (totalCount !== null && totalCount !== access.total_count)) {
      throw new Error("GITHUB_USER_INSTALLATION_ACCESS_INVALID");
    }
    totalCount = access.total_count;
    for (const repository of access.repositories) {
      if (!Number.isSafeInteger(repository?.id) || repository.id < 1 ||
          typeof repository.full_name !== "string" ||
          !/^[A-Za-z0-9-]+\/[A-Za-z0-9_.-]+$/.test(repository.full_name)) {
        throw new Error("GITHUB_USER_INSTALLATION_ACCESS_INVALID");
      }
      authorizedRepositories.push({ id: String(repository.id), repository: repository.full_name.toLowerCase() });
    }
    if (authorizedRepositories.length >= totalCount || access.repositories.length === 0) break;
  }
  if (totalCount === null || authorizedRepositories.length !== totalCount ||
      new Set(authorizedRepositories.map((item) => item.id)).size !== authorizedRepositories.length) {
    throw new Error("GITHUB_USER_INSTALLATION_ACCESS_INVALID");
  }
  const owner = intent.owner_id;
  const accessToken = await sealGithubUserToken(env, owner, identity.id, "access", tokens.access_token);
  const refreshToken = await sealGithubUserToken(env, owner, identity.id, "refresh", tokens.refresh_token);
  const consumedAt = now;
  const completionNonce = secureRandomHex(32);
  const results = await db.batch([
    db.prepare(`UPDATE github_installation_states SET consumed_at=?, completion_nonce=?
      WHERE oauth_state_hash=? AND pending_installation_id=? AND owner_id=?
        AND consumed_at IS NULL AND expires_at>?
        AND NOT EXISTS (SELECT 1 FROM github_owner_identities
          WHERE owner_id=? AND github_user_id<>?)
        AND NOT EXISTS (SELECT 1 FROM github_owner_identities
          WHERE github_user_id=? AND owner_id<>?) RETURNING owner_id`)
      .bind(consumedAt, completionNonce, stateHash, intent.pending_installation_id, intent.owner_id, now,
        intent.owner_id, identity.id, identity.id, intent.owner_id),
    db.prepare(`DELETE FROM github_app_installations WHERE owner_id=(
      SELECT owner_id FROM github_installation_states WHERE oauth_state_hash=? AND completion_nonce=?)`)
      .bind(stateHash, completionNonce),
    db.prepare(`INSERT INTO github_app_installations
      (owner_id, installation_id, account_login, repository_selection, user_authorized_repositories_json,
       access_token_ciphertext, access_token_iv, refresh_token_ciphertext, refresh_token_iv,
       access_token_expires_at, refresh_token_expires_at, connected_at)
      SELECT owner_id, pending_installation_id, pending_account_login, 'selected', ?, ?, ?, ?, ?, ?, ?, ?
      FROM github_installation_states WHERE oauth_state_hash=? AND completion_nonce=?
      ON CONFLICT(owner_id) DO UPDATE SET installation_id=excluded.installation_id,
        account_login=excluded.account_login, repository_selection=excluded.repository_selection,
        user_authorized_repositories_json=excluded.user_authorized_repositories_json,
        access_token_ciphertext=excluded.access_token_ciphertext, access_token_iv=excluded.access_token_iv,
        refresh_token_ciphertext=excluded.refresh_token_ciphertext, refresh_token_iv=excluded.refresh_token_iv,
        access_token_expires_at=excluded.access_token_expires_at,
        refresh_token_expires_at=excluded.refresh_token_expires_at,
        connected_at=excluded.connected_at`)
      .bind(JSON.stringify(authorizedRepositories), accessToken.ciphertext, accessToken.iv,
        refreshToken.ciphertext, refreshToken.iv, now + tokens.access_expires_in,
        now + tokens.refresh_expires_in, now, stateHash, completionNonce),
    db.prepare(`INSERT INTO github_owner_identities (owner_id, github_user_id, verified_at)
      SELECT owner_id, ?, ? FROM github_installation_states
      WHERE oauth_state_hash=? AND completion_nonce=?
      ON CONFLICT(owner_id) DO UPDATE SET verified_at=excluded.verified_at
        WHERE github_owner_identities.github_user_id=excluded.github_user_id`)
      .bind(identity.id, now, stateHash, completionNonce),
  ]);
  if (results?.[0]?.results?.length !== 1 || (results?.[2]?.meta?.changes ?? 0) !== 1 ||
      (results?.[3]?.meta?.changes ?? 0) !== 1) {
    const existing = await db.prepare(`SELECT owner_id FROM github_owner_identities
      WHERE github_user_id=?`).bind(identity.id).first();
    if (existing && existing.owner_id !== intent.owner_id) throw new Error("GITHUB_IDENTITY_ALREADY_LINKED");
    const ownerIdentity = await db.prepare(`SELECT github_user_id FROM github_owner_identities
      WHERE owner_id=?`).bind(intent.owner_id).first();
    if (ownerIdentity && ownerIdentity.github_user_id !== identity.id) {
      throw new Error("GITHUB_IDENTITY_CHANGE_REQUIRES_RELINK");
    }
    throw new Error("GITHUB_INSTALLATION_STATE_REPLAYED");
  }
  return { connected: true, account_login: intent.pending_account_login, repository_selection: "selected" };
}

export async function githubConnectionStatus(db, owner) {
  if (!isValidOwnerId(owner)) throw new Error("GITHUB_CONNECTION_INVALID");
  const row = await db.prepare(`SELECT account_login, repository_selection, connected_at
    FROM github_app_installations WHERE owner_id=?`).bind(owner).first();
  return row ? { connected: true, account_login: row.account_login,
    repository_selection: row.repository_selection, connected_at: row.connected_at }
    : { connected: false };
}

export async function disconnectGithubApp(db, owner) {
  if (!isValidOwnerId(owner)) throw new Error("GITHUB_CONNECTION_INVALID");
  await db.prepare(`DELETE FROM github_app_installations WHERE owner_id=?`).bind(owner).run();
  return { connected: false, disconnected: true };
}

export async function listOwnedGithubRepositories(env, db, owner, options = {}) {
  const connection = await getOwnedGithubInstallation(db, owner);
  if (!connection) throw new Error("GITHUB_CONNECTION_REQUIRED");
  const identity = await db.prepare(`SELECT github_user_id FROM github_owner_identities WHERE owner_id=?`)
    .bind(owner).first();
  if (!identity || !/^[1-9][0-9]{0,19}$/.test(identity.github_user_id || "")) {
    throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED");
  }
  const userToken = await currentGithubUserToken(env, db, owner, connection, identity.github_user_id, options);
  const currentIdentity = await readGithubOAuthIdentity(userToken, options.fetchImpl || fetch);
  if (currentIdentity.id !== identity.github_user_id) throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED");
  let authorized;
  try { authorized = JSON.parse(connection.user_authorized_repositories_json); }
  catch { throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED"); }
  if (!Array.isArray(authorized) || authorized.length > 500 ||
      authorized.some((item) => !item || typeof item !== "object" ||
        !/^[1-9][0-9]{0,19}$/.test(item.id || "") ||
        typeof item.repository !== "string" || !/^[a-z0-9-]+\/[a-z0-9_.-]+$/.test(item.repository))) {
    throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED");
  }
  const userRepositories = [];
  let totalCount = null;
  for (let page = 1; page <= 20; page += 1) {
    const access = await githubApiWithUserToken(
      `/user/installations/${connection.installation_id}/repositories?per_page=25&page=${page}`,
      userToken, options.fetchImpl || fetch);
    if (!Number.isSafeInteger(access.total_count) || access.total_count < 0 || access.total_count > 500 ||
        !Array.isArray(access.repositories) || access.repositories.length > 25 ||
        (totalCount !== null && totalCount !== access.total_count)) {
      throw new Error("GITHUB_USER_INSTALLATION_ACCESS_INVALID");
    }
    totalCount = access.total_count;
    for (const repo of access.repositories) {
      if (!Number.isSafeInteger(repo?.id) || repo.id < 1 || typeof repo.full_name !== "string" ||
          !/^[A-Za-z0-9-]+\/[A-Za-z0-9_.-]+$/.test(repo.full_name)) {
        throw new Error("GITHUB_USER_INSTALLATION_ACCESS_INVALID");
      }
      userRepositories.push({ id: String(repo.id), repository: repo.full_name.toLowerCase() });
    }
    if (userRepositories.length >= totalCount || access.repositories.length === 0) break;
  }
  if (totalCount === null || userRepositories.length !== totalCount ||
      new Set(userRepositories.map((item) => item.id)).size !== userRepositories.length) {
    throw new Error("GITHUB_USER_INSTALLATION_ACCESS_INVALID");
  }
  const originallyAuthorizedIds = new Set(authorized.map((item) => item.id));
  const currentlyAuthorizedIds = new Set(userRepositories.map((item) => item.id));
  const installationRepositories = await listGithubInstallationRepositories(env, connection.installation_id, options);
  return installationRepositories.filter((repository) => originallyAuthorizedIds.has(repository.id) &&
    currentlyAuthorizedIds.has(repository.id));
}

export async function getOwnedGithubInstallation(db, owner) {
  if (!isValidOwnerId(owner)) throw new Error("GITHUB_CONNECTION_INVALID");
  return db.prepare(`SELECT installation_id, account_login, repository_selection, user_authorized_repositories_json,
      access_token_ciphertext, access_token_iv, refresh_token_ciphertext, refresh_token_iv,
      access_token_expires_at, refresh_token_expires_at
    FROM github_app_installations WHERE owner_id=?`).bind(owner).first();
}

/** Mint a short-lived read token only for a repository selected by this Sites owner. */
export async function createOwnedRepositoryReadToken(env, db, owner, repository, options = {}) {
  if (!githubAppConfigured(env) || !githubAppOwnerConnectionConfigured(env)) {
    throw new Error("GITHUB_APP_NOT_CONFIGURED");
  }
  const connection = await getOwnedGithubInstallation(db, owner);
  if (!connection) throw new Error("GITHUB_CONNECTION_REQUIRED");
  const repositories = await listOwnedGithubRepositories(env, db, owner, options);
  if (!repositories.some((item) => item.repository.toLowerCase() === repository.toLowerCase())) {
    throw new Error("GITHUB_REPOSITORY_NOT_SELECTED");
  }
  return createGithubInstallationToken(env, connection.installation_id, repository, options);
}

export const GITHUB_INSTALL_STATE_TTL_SECONDS = INSTALL_STATE_TTL_SECONDS;
