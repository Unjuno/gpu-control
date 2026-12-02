import { sha256Bytes, sha256Hex as sha256 } from "./sha256.js";
import { encodeBase64Url } from "./base64url.js";
import { secureRandomBase64Url, secureRandomHex } from "./secure_random.js";
import { isValidOwnerId } from "./owner_identity.js";
import { githubAppJwtConfigured, githubAppSlug as configuredGithubAppSlug } from "./github_app_jwt.js";
import {
  isValidGithubInstallation,
  isValidGithubInstallationId,
  verifyGithubInstallation,
} from "./github_app_installation_api.js";
import {
  exchangeGithubOAuthCode as exchangeGithubUserOAuthCode,
  githubUserOAuthClientSettings,
  githubUserOAuthConfigured,
  readGithubOAuthIdentity,
} from "./github_user_oauth.js";
import { listUserAccessibleInstallationRepositories } from "./github_user_installation_access.js";
import {
  githubTokenStorageConfigured as githubAppTokenStorageConfigured,
  sealGithubUserToken,
} from "./github_user_token_vault.js";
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

export const GITHUB_INSTALL_STATE_TTL_SECONDS = INSTALL_STATE_TTL_SECONDS;
