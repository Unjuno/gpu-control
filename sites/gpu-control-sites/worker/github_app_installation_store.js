import { isValidOwnerId } from "./owner_identity.js";

export const MAX_GITHUB_INSTALLATIONS_PER_OWNER = 20;

async function getGithubInstallationCount(db, owner) {
  return db.prepare(`SELECT COUNT(*) AS count FROM github_app_installations WHERE owner_id=?`)
    .bind(owner).first();
}

export async function hasGithubInstallationCapacity(db, owner) {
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
export function claimGithubInstallationOAuthCompletion(db, {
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
