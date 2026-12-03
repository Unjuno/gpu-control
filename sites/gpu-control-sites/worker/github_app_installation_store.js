import { isValidOwnerId } from "./owner_identity.js";

export const MAX_GITHUB_INSTALLATIONS_PER_OWNER = 20;

async function getGithubInstallationCount(db, owner) {
  return db.prepare(`SELECT COUNT(*) AS count FROM github_app_installations WHERE owner_id=?`)
    .bind(owner).first();
}

async function hasGithubInstallationCapacity(db, owner) {
  const count = await getGithubInstallationCount(db, owner);
  return count?.count < MAX_GITHUB_INSTALLATIONS_PER_OWNER;
}

/** Reject another setup flow before it creates a durable one-time intent. */
export async function assertGithubInstallationCapacity(db, owner) {
  if (!isValidOwnerId(owner)) throw new Error("GITHUB_CONNECTION_INVALID");
  if (!(await hasGithubInstallationCapacity(db, owner))) {
    throw new Error("GITHUB_INSTALLATION_LIMIT_REACHED");
  }
}

/** Prepare the atomic one-use completion claim, including the owner capacity CAS. */
function claimGithubInstallationOAuthCompletion(db, {
  consumedAt,
  completionNonce,
  stateHash,
  installationId,
  owner,
  now,
  githubUserId,
}) {
  return db.prepare(`UPDATE github_installation_states SET consumed_at=?, completion_nonce=?
    WHERE oauth_state_hash=? AND pending_installation_id=? AND owner_id=?
      AND consumed_at IS NULL AND expires_at>?
      AND NOT EXISTS (SELECT 1 FROM github_owner_identities
        WHERE owner_id=? AND github_user_id<>?)
      AND NOT EXISTS (SELECT 1 FROM github_owner_identities
        WHERE github_user_id=? AND owner_id<>?)
      AND NOT EXISTS (SELECT 1 FROM github_app_installations
        WHERE installation_id=? AND owner_id<>?)
      AND (EXISTS (SELECT 1 FROM github_app_installations
        WHERE owner_id=? AND installation_id=?)
        OR (SELECT COUNT(*) FROM github_app_installations WHERE owner_id=?) < ?)
    RETURNING owner_id`).bind(
    consumedAt, completionNonce, stateHash, installationId, owner, now,
    owner, githubUserId, githubUserId, owner, installationId, owner,
    owner, installationId, owner, MAX_GITHUB_INSTALLATIONS_PER_OWNER,
  );
}

/** Persist one verified OAuth completion and classify all atomic-claim conflicts. */
export async function persistGithubInstallationOAuthCompletion(db, {
  consumedAt,
  completionNonce,
  stateHash,
  installationId,
  owner,
  now,
  githubUserId,
  accessToken,
  refreshToken,
  accessTokenExpiresAt,
  refreshTokenExpiresAt,
  repositorySelection,
  authorizedRepositories,
}) {
  const results = await db.batch([
    claimGithubInstallationOAuthCompletion(db, {
      consumedAt, completionNonce, stateHash, installationId, owner, now, githubUserId,
    }),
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
      .bind(githubUserId, now, accessToken.ciphertext, accessToken.iv, refreshToken.ciphertext,
        refreshToken.iv, accessTokenExpiresAt, refreshTokenExpiresAt, stateHash, completionNonce),
    db.prepare(`INSERT INTO github_app_installations
      (owner_id, installation_id, account_login, repository_selection, connected_at,
       user_authorized_repositories_json)
      SELECT owner_id, pending_installation_id, pending_account_login, ?, ?, ?
      FROM github_installation_states WHERE oauth_state_hash=? AND completion_nonce=?
      ON CONFLICT(owner_id, installation_id) DO UPDATE SET
        account_login=excluded.account_login, repository_selection=excluded.repository_selection,
        connected_at=excluded.connected_at,
        user_authorized_repositories_json=excluded.user_authorized_repositories_json`)
      .bind(repositorySelection, now, JSON.stringify(authorizedRepositories), stateHash, completionNonce),
  ]);
  if (results?.[0]?.results?.length === 1 && (results?.[1]?.meta?.changes ?? 0) === 1 &&
      (results?.[2]?.meta?.changes ?? 0) === 1) return;

  const installationOwner = await db.prepare(`SELECT owner_id FROM github_app_installations
    WHERE installation_id=?`).bind(installationId).first();
  if (installationOwner && installationOwner.owner_id !== owner) {
    throw new Error("GITHUB_INSTALLATION_ALREADY_LINKED");
  }
  if (!installationOwner && !(await hasGithubInstallationCapacity(db, owner))) {
    throw new Error("GITHUB_INSTALLATION_LIMIT_REACHED");
  }
  const existing = await db.prepare(`SELECT owner_id FROM github_owner_identities
    WHERE github_user_id=?`).bind(githubUserId).first();
  if (existing && existing.owner_id !== owner) throw new Error("GITHUB_IDENTITY_ALREADY_LINKED");
  const ownerIdentity = await db.prepare(`SELECT github_user_id FROM github_owner_identities
    WHERE owner_id=?`).bind(owner).first();
  if (ownerIdentity && ownerIdentity.github_user_id !== githubUserId) {
    throw new Error("GITHUB_IDENTITY_CHANGE_REQUIRES_RELINK");
  }
  throw new Error("GITHUB_INSTALLATION_STATE_REPLAYED");
}

/** Read the owner's bounded App installation set from its durable connection record. */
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

/** Remove the owner's App installations and erase the stored user-token envelope. */
export async function disconnectGithubInstallation(db, owner) {
  await db.batch([
    db.prepare(`DELETE FROM github_app_installations WHERE owner_id=?`).bind(owner),
    db.prepare(`UPDATE github_owner_identities SET access_token_ciphertext='', access_token_iv='',
      refresh_token_ciphertext='', refresh_token_iv='', access_token_expires_at=0,
      refresh_token_expires_at=0 WHERE owner_id=?`).bind(owner),
  ]);
}
