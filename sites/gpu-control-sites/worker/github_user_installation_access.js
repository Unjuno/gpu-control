import { githubApiWithUserToken } from "./github_user_oauth.js";
import { isValidGithubInstallationId } from "./github_app_installation_api.js";
import {
  isValidGithubOwnerLogin,
  isValidGithubRepositoryFullName,
  isValidGithubRepositoryName,
} from "./github_repository_identity.js";
import { GITHUB_REPOSITORY_PAGE_SIZE as PAGE_SIZE,
  MAX_GITHUB_REPOSITORIES_PER_INSTALLATION as MAX_REPOSITORIES,
  MAX_GITHUB_REPOSITORY_PAGES_PER_INSTALLATION } from "./github_repository_access_policy.js";

/** Resolve one explicitly named repository through the linked GitHub user's current access. */
export async function getUserAccessibleRepository(owner, repository, userToken, fetchImpl = fetch) {
  if (!isValidGithubOwnerLogin(owner) || !isValidGithubRepositoryName(repository)) {
    throw new Error("GITHUB_USER_INSTALLATION_ACCESS_INVALID");
  }
  const result = await githubApiWithUserToken(`/repos/${owner}/${repository}`, userToken, fetchImpl);
  if (!Number.isSafeInteger(result?.id) || result.id < 1 ||
      !isValidGithubRepositoryFullName(result.full_name) ||
      result.full_name.toLowerCase() !== `${owner}/${repository}`.toLowerCase() ||
      typeof result.owner?.login !== "string" || result.owner.login.toLowerCase() !== owner.toLowerCase()) {
    throw new Error("GITHUB_USER_INSTALLATION_ACCESS_INVALID");
  }
  return { id: String(result.id), repository: result.full_name.toLowerCase() };
}

/** Verify exact user access to an installation without enumerating its repository set. */
export async function verifyUserAccessibleInstallation(installationId, accountLogin, userToken,
  fetchImpl = fetch) {
  if (!isValidGithubInstallationId(installationId) || !isValidGithubOwnerLogin(accountLogin) ||
      typeof userToken !== "string" || userToken.length === 0) {
    throw new Error("GITHUB_USER_INSTALLATION_ACCESS_INVALID");
  }
  const access = await githubApiWithUserToken(`/user/installations/${installationId}/repositories?per_page=1`,
    userToken, fetchImpl, { notFoundCode: "GITHUB_USER_INSTALLATION_ACCESS_INVALID" });
  if (!Number.isSafeInteger(access?.total_count) || access.total_count < 0 ||
      !Array.isArray(access.repositories) || access.repositories.length > 1 ||
      (access.total_count === 0 && access.repositories.length !== 0) ||
      (access.total_count > 0 && access.repositories.length !== 1)) {
    throw new Error("GITHUB_USER_INSTALLATION_ACCESS_INVALID");
  }
  if (access.total_count === 0) return;
  const repository = access.repositories[0];
  const repositoryOwner = typeof repository?.full_name === "string"
    ? repository.full_name.split("/", 1)[0] : null;
  if (!Number.isSafeInteger(repository?.id) || repository.id < 1 ||
      !isValidGithubRepositoryFullName(repository?.full_name) ||
      !isValidGithubOwnerLogin(repositoryOwner) || repositoryOwner.toLowerCase() !== accountLogin.toLowerCase() ||
      typeof repository.owner?.login !== "string" ||
      repository.owner.login.toLowerCase() !== accountLogin.toLowerCase()) {
    throw new Error("GITHUB_USER_INSTALLATION_ACCESS_INVALID");
  }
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
          !isValidGithubRepositoryFullName(repository?.full_name)) {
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
