import { githubApiWithUserToken } from "./github_user_oauth.js";
import { isValidGithubInstallationId } from "./github_app_installation_api.js";
import { GITHUB_REPOSITORY_PAGE_SIZE as PAGE_SIZE,
  MAX_GITHUB_REPOSITORIES_PER_INSTALLATION as MAX_REPOSITORIES,
  MAX_GITHUB_REPOSITORY_PAGES_PER_INSTALLATION } from "./github_repository_access_policy.js";

const REPOSITORY_OWNER_PATTERN = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38}[A-Za-z0-9])?$/;
const REPOSITORY_NAME_PATTERN = /^[A-Za-z0-9_.-]{1,100}$/;

/** Resolve one explicitly named repository through the linked GitHub user's current access. */
export async function getUserAccessibleRepository(owner, repository, userToken, fetchImpl = fetch) {
  if (typeof owner !== "string" || !REPOSITORY_OWNER_PATTERN.test(owner) ||
      typeof repository !== "string" || !REPOSITORY_NAME_PATTERN.test(repository)) {
    throw new Error("GITHUB_USER_INSTALLATION_ACCESS_INVALID");
  }
  const result = await githubApiWithUserToken(`/repos/${owner}/${repository}`, userToken, fetchImpl);
  if (!Number.isSafeInteger(result?.id) || result.id < 1 ||
      typeof result.full_name !== "string" ||
      !/^[A-Za-z0-9-]+\/[A-Za-z0-9_.-]+$/.test(result.full_name) ||
      result.full_name.toLowerCase() !== `${owner}/${repository}`.toLowerCase() ||
      typeof result.owner?.login !== "string" || result.owner.login.toLowerCase() !== owner.toLowerCase()) {
    throw new Error("GITHUB_USER_INSTALLATION_ACCESS_INVALID");
  }
  return { id: String(result.id), repository: result.full_name.toLowerCase() };
}

/** Read the complete, bounded repository set the authenticated GitHub user can access through an installation. */
export async function listUserAccessibleInstallationRepositories(installationId, userToken, fetchImpl = fetch) {
  if (!isValidGithubInstallationId(installationId) || typeof userToken !== "string" || userToken.length === 0) {
    throw new Error("GITHUB_USER_INSTALLATION_ACCESS_INVALID");
  }
  const repositories = [];
  let totalCount = null;
  for (let page = 1; page <= MAX_GITHUB_REPOSITORY_PAGES_PER_INSTALLATION; page += 1) {
    const access = await githubApiWithUserToken(
      `/user/installations/${installationId}/repositories?per_page=${PAGE_SIZE}&page=${page}`,
      userToken, fetchImpl);
    if (!Number.isSafeInteger(access.total_count) || access.total_count < 0 ||
        access.total_count > MAX_REPOSITORIES || !Array.isArray(access.repositories) ||
        access.repositories.length > PAGE_SIZE ||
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
      repositories.push({ id: String(repository.id), repository: repository.full_name.toLowerCase() });
    }
    if (repositories.length >= totalCount || access.repositories.length === 0) break;
  }
  if (totalCount === null || repositories.length !== totalCount ||
      new Set(repositories.map((item) => item.id)).size !== repositories.length) {
    throw new Error("GITHUB_USER_INSTALLATION_ACCESS_INVALID");
  }
  return repositories;
}
