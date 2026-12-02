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
  verifyGithubInstallation,
} from "./github_app_installation_api.js";
import {
  exchangeGithubOAuthCode as exchangeGithubUserOAuthCode,
  githubUserOAuthClientSettings,
  githubUserOAuthConfigured,
  readGithubOAuthIdentity,
  refreshGithubOAuthToken,
} from "./github_user_oauth.js";
import {
  getUserAccessibleRepository,
  listUserAccessibleInstallationRepositories,
} from "./github_user_installation_access.js";
import { MAX_GITHUB_REPOSITORIES_PER_OWNER } from "./github_repository_access_policy.js";
import { isValidGithubRepositoryFullName } from "./github_repository_identity.js";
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
export const MAX_GITHUB_INSTALLATIONS_PER_OWNER = 20;
export const GITHUB_APP_SETUP_GUIDE_URL =
  "https://github.com/Unjuno/gpu-control/blob/main/docs/CHATGPT_SETUP.md#connecting-owner-repositories-on-github";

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
  const count = await db.prepare(`SELECT COUNT(*) AS count FROM github_app_installations WHERE owner_id=?`)
    .bind(owner).first();
  if (count?.count >= MAX_GITHUB_INSTALLATIONS_PER_OWNER) throw new Error("GITHUB_INSTALLATION_LIMIT_REACHED");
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

async function getOwnedGithubUserIdentity(db, owner) {
  return db.prepare(`SELECT github_user_id, access_token_ciphertext, access_token_iv,
      refresh_token_ciphertext, refresh_token_iv, access_token_expires_at, refresh_token_expires_at
    FROM github_owner_identities WHERE owner_id=?`).bind(owner).first();
}

async function currentGithubUserToken(env, db, owner, identity, options = {}) {
  const now = options.now ?? Math.floor(Date.now() / 1000);
  if (identity.access_token_expires_at > now + 60) {
    return openGithubUserToken(env, owner, identity.github_user_id, "access", identity);
  }
  if (identity.refresh_token_expires_at <= now) throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED");
  const fetchImpl = options.fetchImpl || fetch;
  let refreshToken;
  try { refreshToken = await openGithubUserToken(env, owner, identity.github_user_id, "refresh", identity); }
  catch { throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED"); }
  let refreshed;
  try { refreshed = await refreshGithubOAuthToken(env, refreshToken, fetchImpl); }
  catch {
    // Another simultaneous request may have rotated the one-time refresh token.
    const latest = await getOwnedGithubUserIdentity(db, owner);
    if (latest?.access_token_expires_at > now + 60) {
      return openGithubUserToken(env, owner, identity.github_user_id, "access", latest);
    }
    throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED");
  }
  const access = await sealGithubUserToken(env, owner, identity.github_user_id, "access", refreshed.access_token);
  const refresh = await sealGithubUserToken(env, owner, identity.github_user_id, "refresh", refreshed.refresh_token);
  const updated = await db.prepare(`UPDATE github_owner_identities SET
    access_token_ciphertext=?, access_token_iv=?, refresh_token_ciphertext=?, refresh_token_iv=?,
    access_token_expires_at=?, refresh_token_expires_at=?
    WHERE owner_id=? AND github_user_id=?`).bind(access.ciphertext, access.iv, refresh.ciphertext,
      refresh.iv, now + refreshed.expires_in, now + refreshed.refresh_token_expires_in,
      owner, identity.github_user_id).run();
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
  const installation = await verifyGithubInstallation(env, intent.pending_installation_id, { fetchImpl });
  // All-repository installations do not need a repository snapshot. Resolve
  // exact user access only when a source repository is selected. This avoids
  // making connection success depend on the bounded discovery-list limit.
  const authorizedRepositories = installation.repository_selection === "selected"
    ? await listUserAccessibleInstallationRepositories(intent.pending_installation_id, tokens.access_token, fetchImpl)
    : [];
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
          WHERE github_user_id=? AND owner_id<>?)
        AND NOT EXISTS (SELECT 1 FROM github_app_installations
          WHERE installation_id=? AND owner_id<>?) RETURNING owner_id`)
      .bind(consumedAt, completionNonce, stateHash, intent.pending_installation_id, intent.owner_id, now,
        intent.owner_id, identity.id, identity.id, intent.owner_id, intent.pending_installation_id, intent.owner_id),
    db.prepare(`INSERT INTO github_owner_identities
      (owner_id, github_user_id, verified_at, access_token_ciphertext, access_token_iv,
       refresh_token_ciphertext, refresh_token_iv, access_token_expires_at, refresh_token_expires_at)
      SELECT owner_id, ?, ?, ?, ?, ?, ?, ?, ?
      FROM github_installation_states WHERE oauth_state_hash=? AND completion_nonce=?
      ON CONFLICT(owner_id) DO UPDATE SET verified_at=excluded.verified_at,
        access_token_ciphertext=excluded.access_token_ciphertext, access_token_iv=excluded.access_token_iv,
        refresh_token_ciphertext=excluded.refresh_token_ciphertext, refresh_token_iv=excluded.refresh_token_iv,
        access_token_expires_at=excluded.access_token_expires_at,
        refresh_token_expires_at=excluded.refresh_token_expires_at
        WHERE github_owner_identities.github_user_id=excluded.github_user_id`)
      .bind(identity.id, now, accessToken.ciphertext, accessToken.iv, refreshToken.ciphertext,
        refreshToken.iv, now + tokens.access_expires_in, now + tokens.refresh_expires_in,
        stateHash, completionNonce),
    db.prepare(`INSERT INTO github_app_installations
      (owner_id, installation_id, account_login, repository_selection, connected_at,
       user_authorized_repositories_json)
      SELECT owner_id, pending_installation_id, pending_account_login, ?, ?, ?
      FROM github_installation_states WHERE oauth_state_hash=? AND completion_nonce=?
      ON CONFLICT(owner_id, installation_id) DO UPDATE SET
        account_login=excluded.account_login, repository_selection=excluded.repository_selection,
        connected_at=excluded.connected_at,
        user_authorized_repositories_json=excluded.user_authorized_repositories_json`)
      .bind(installation.repository_selection, now, JSON.stringify(authorizedRepositories), stateHash, completionNonce),
  ]);
  if (results?.[0]?.results?.length !== 1 || (results?.[1]?.meta?.changes ?? 0) !== 1 ||
      (results?.[2]?.meta?.changes ?? 0) !== 1) {
    const installationOwner = await db.prepare(`SELECT owner_id FROM github_app_installations
      WHERE installation_id=?`).bind(intent.pending_installation_id).first();
    if (installationOwner && installationOwner.owner_id !== intent.owner_id) {
      throw new Error("GITHUB_INSTALLATION_ALREADY_LINKED");
    }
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
  await db.batch([
    db.prepare(`DELETE FROM github_app_installations WHERE owner_id=?`).bind(owner),
    db.prepare(`UPDATE github_owner_identities SET access_token_ciphertext='', access_token_iv='',
      refresh_token_ciphertext='', refresh_token_iv='', access_token_expires_at=0,
      refresh_token_expires_at=0 WHERE owner_id=?`).bind(owner),
  ]);
  return { connected: false, disconnected: true };
}

export async function getOwnedGithubInstallations(db, owner) {
  if (!isValidOwnerId(owner)) throw new Error("GITHUB_CONNECTION_INVALID");
  const result = await db.prepare(`SELECT installation_id, account_login, repository_selection,
      user_authorized_repositories_json, connected_at
    FROM github_app_installations WHERE owner_id=? ORDER BY connected_at, installation_id
    LIMIT ?`).bind(owner, MAX_GITHUB_INSTALLATIONS_PER_OWNER + 1).all();
  if (!Array.isArray(result?.results) || result.results.length > MAX_GITHUB_INSTALLATIONS_PER_OWNER) {
    throw new Error("GITHUB_INSTALLATION_LIMIT_REACHED");
  }
  return result.results;
}

function readAuthorizedRepositorySnapshot(connection) {
  let authorized;
  try { authorized = JSON.parse(connection.user_authorized_repositories_json); }
  catch { throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED"); }
  if (!Array.isArray(authorized) || authorized.length > MAX_GITHUB_REPOSITORIES_PER_OWNER ||
      authorized.some((item) => !item || typeof item !== "object" ||
        !/^[1-9][0-9]{0,19}$/.test(item.id || "") ||
        !isValidGithubRepositoryFullName(item.repository) || item.repository !== item.repository.toLowerCase())) {
    throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED");
  }
  return authorized;
}

async function getVerifiedOwnedGithubUserToken(env, db, owner, options = {}) {
  const identity = await getOwnedGithubUserIdentity(db, owner);
  if (!identity || !/^[1-9][0-9]{0,19}$/.test(identity.github_user_id || "")) {
    throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED");
  }
  const userToken = await currentGithubUserToken(env, db, owner, identity, options);
  const currentIdentity = await readGithubOAuthIdentity(userToken, options.fetchImpl || fetch);
  if (currentIdentity.id !== identity.github_user_id) throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED");
  return userToken;
}

async function listOwnedGithubRepositoryAccess(env, db, owner, options = {}) {
  const installations = await getOwnedGithubInstallations(db, owner);
  if (installations.length === 0) throw new Error("GITHUB_CONNECTION_REQUIRED");
  const userToken = await getVerifiedOwnedGithubUserToken(env, db, owner, options);
  const repositoriesById = new Map();
  for (const connection of installations) {
    const authorized = readAuthorizedRepositorySnapshot(connection);
    const userRepositories = await listUserAccessibleInstallationRepositories(
      connection.installation_id, userToken, options.fetchImpl || fetch);
    const currentlyAuthorizedIds = new Set(userRepositories.map((item) => item.id));
    const installationRepositories = await listGithubInstallationRepositories(env, connection.installation_id, options);
    const originallyAuthorizedIds = new Set(authorized.map((item) => item.id));
    const installationWasAll = connection.repository_selection === "all";
    for (const repository of installationRepositories) {
      if (currentlyAuthorizedIds.has(repository.id) && (installationWasAll || originallyAuthorizedIds.has(repository.id)) &&
          !repositoriesById.has(repository.id)) {
        repositoriesById.set(repository.id, { ...repository, installation_id: connection.installation_id });
      }
    }
    if (repositoriesById.size > MAX_GITHUB_REPOSITORIES_PER_OWNER) {
      throw new Error("GITHUB_REPOSITORY_LIMIT_REACHED");
    }
  }
  return [...repositoriesById.values()].sort((left, right) => left.repository.localeCompare(right.repository));
}

export async function listOwnedGithubRepositories(env, db, owner, options = {}) {
  const accessible = await listOwnedGithubRepositoryAccess(env, db, owner, options);
  return accessible.map(({ installation_id: _installationId, ...repository }) => repository);
}

/** Mint a short-lived read token after exact user access and installation scope are both verified. */
export async function createOwnedRepositoryReadToken(env, db, owner, repository, options = {}) {
  if (!githubAppConfigured(env) || !githubAppOwnerConnectionConfigured(env)) {
    throw new Error("GITHUB_APP_NOT_CONFIGURED");
  }
  if (!isValidGithubRepositoryFullName(repository)) {
    throw new Error("GITHUB_REPOSITORY_NOT_SELECTED");
  }
  const installations = await getOwnedGithubInstallations(db, owner);
  if (installations.length === 0) throw new Error("GITHUB_CONNECTION_REQUIRED");
  const userToken = await getVerifiedOwnedGithubUserToken(env, db, owner, options);
  const [accountLogin, repositoryName] = repository.split("/");
  const matchingInstallations = installations.filter((item) =>
    item.account_login.toLowerCase() === accountLogin.toLowerCase());
  if (matchingInstallations.length === 0) throw new Error("GITHUB_REPOSITORY_NOT_SELECTED");

  const fetchImpl = options.fetchImpl || fetch;
  const userRepository = await getUserAccessibleRepository(accountLogin, repositoryName, userToken, fetchImpl);
  for (const installation of matchingInstallations) {
    if (installation.repository_selection === "selected") {
      const originallyAuthorized = readAuthorizedRepositorySnapshot(installation);
      if (!originallyAuthorized.some((item) => item.id === userRepository.id)) continue;
    } else if (installation.repository_selection !== "all") {
      throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED");
    }
    try {
      return await createGithubInstallationToken(env, installation.installation_id,
        userRepository.repository, options);
    } catch (error) {
      if (error?.message === "GITHUB_INSTALLATION_TOKEN_SCOPE_INVALID") continue;
      throw error;
    }
  }
  throw new Error("GITHUB_REPOSITORY_NOT_SELECTED");
}

export const GITHUB_INSTALL_STATE_TTL_SECONDS = INSTALL_STATE_TTL_SECONDS;
