import { isValidOwnerId } from "./owner_identity.js";

export const MAX_GITHUB_INSTALLATIONS_PER_OWNER = 20;

/** Reject another setup flow before it creates a durable one-time intent. */
export async function assertGithubInstallationCapacity(db, owner) {
  if (!isValidOwnerId(owner)) throw new Error("GITHUB_CONNECTION_INVALID");
  const count = await db.prepare(`SELECT COUNT(*) AS count FROM github_app_installations WHERE owner_id=?`)
    .bind(owner).first();
  if (count?.count >= MAX_GITHUB_INSTALLATIONS_PER_OWNER) {
    throw new Error("GITHUB_INSTALLATION_LIMIT_REACHED");
  }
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
