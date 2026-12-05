import { githubAppConfigured, githubAppOwnerConnectionConfigured } from "./github_app_configuration.js";
import { getOwnedGithubInstallations } from "./github_app_installation_store.js";
import { createGithubInstallationToken, listGithubInstallationRepositories, verifyGithubInstallation } from "./github_app_installation_api.js";
import { readGithubOAuthIdentity, refreshGithubOAuthToken } from "./github_user_oauth.js";
import {
  getUserAccessibleRepository,
  listUserAccessibleInstallationRepositories,
} from "./github_user_installation_access.js";
import { MAX_GITHUB_REPOSITORIES_PER_OWNER } from "./github_repository_access_policy.js";
import { isValidGithubRepositoryFullName } from "./github_repository_identity.js";
import { openGithubUserToken, sealGithubUserToken } from "./github_user_token_vault.js";
import { parseJsonTextOrNull } from "./json_codec.js";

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

function readAuthorizedRepositorySnapshot(connection) {
  const authorized = parseJsonTextOrNull(connection.user_authorized_repositories_json);
  if (authorized === null) throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED");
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
    let installationRepositories;
    try {
      installationRepositories = await listGithubInstallationRepositories(env, connection.installation_id, options);
    } catch (error) {
      if (error?.message === "GITHUB_INSTALLATION_UNAVAILABLE") continue;
      throw error;
    }
    const userRepositories = await listUserAccessibleInstallationRepositories(
      connection.installation_id, userToken, options.fetchImpl || fetch);
    const currentlyAuthorizedIds = new Set(userRepositories.map((item) => item.id));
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
  // account_login is display metadata captured at connection time and can become stale
  // after a GitHub account rename. Resolve each owner-bound installation by its stable ID.
  const matchingInstallations = [];
  for (const item of installations) {
    let liveInstallation;
    try { liveInstallation = await verifyGithubInstallation(env, item.installation_id, options); }
    catch (error) {
      if (error?.message === "GITHUB_INSTALLATION_NOT_FOUND" ||
          error?.message === "GITHUB_INSTALLATION_SCOPE_INVALID") continue;
      throw error;
    }
    // The stored selection is the owner-approved authorization ceiling. Live
    // token minting separately enforces current GitHub installation coverage.
    if (liveInstallation.account.login.toLowerCase() === accountLogin.toLowerCase()) {
      matchingInstallations.push(item);
    }
  }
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
        userRepository.repository, userRepository.id, options);
    } catch (error) {
      if (error?.message === "GITHUB_INSTALLATION_TOKEN_SCOPE_INVALID") continue;
      throw error;
    }
  }
  throw new Error("GITHUB_REPOSITORY_NOT_SELECTED");
}
