import { isValidOwnerId } from "./owner_identity.js";

export const MAX_GITHUB_INSTALLATIONS_PER_OWNER = 20;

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
