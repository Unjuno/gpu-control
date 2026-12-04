import { createGithubAppJwt } from "./github_app_jwt.js";
import { githubJson } from "./github_json.js";
import { GITHUB_REPOSITORY_PAGE_SIZE as REPOSITORY_PAGE_SIZE,
  MAX_GITHUB_REPOSITORIES_PER_INSTALLATION, MAX_GITHUB_REPOSITORY_PAGES_PER_INSTALLATION }
  from "./github_repository_access_policy.js";

const API_ORIGIN = "https://api.github.com";
const API_VERSION = "2022-11-28";

export function isValidGithubInstallationId(value) {
  return typeof value === "string" && /^[1-9][0-9]{0,19}$/.test(value);
}

export function hasGithubAppReadOnlyPermissions(value) {
  return value && typeof value === "object" && !Array.isArray(value) &&
    Object.keys(value).sort().join(",") === "contents,metadata" &&
    value.contents === "read" && value.metadata === "read";
}

export function isValidGithubInstallation(value, expectedId) {
  return value && typeof value === "object" && String(value.id) === expectedId &&
    value.suspended_at == null && ["selected", "all"].includes(value.repository_selection) &&
    typeof value.account?.login === "string" && /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38}[A-Za-z0-9])?$/.test(value.account.login) &&
    hasGithubAppReadOnlyPermissions(value.permissions);
}

async function appRequest(env, path, { method = "GET", body, fetchImpl = fetch, now,
  missingInstallationAsUnavailable = false } = {}) {
  if (!path.startsWith("/app/") || path.includes("..")) throw new Error("GITHUB_APP_API_FAILED");
  const jwt = await createGithubAppJwt(env, now);
  let response;
  try {
    response = await fetchImpl(`${API_ORIGIN}${path}`, { method, redirect: "error",
      headers: { accept: "application/vnd.github+json", authorization: `Bearer ${jwt}`,
        "x-github-api-version": API_VERSION, ...(body ? { "content-type": "application/json" } : {}) },
      ...(body ? { body: JSON.stringify(body) } : {}), signal: AbortSignal.timeout(5_000) });
  } catch {
    throw new Error("GITHUB_APP_API_FAILED");
  }
  if (missingInstallationAsUnavailable && [404, 410].includes(response.status)) {
    throw new Error("GITHUB_INSTALLATION_UNAVAILABLE");
  }
  return githubJson(response);
}

export async function verifyGithubInstallation(env, installationId, options = {}) {
  if (!isValidGithubInstallationId(installationId)) throw new Error("GITHUB_CONNECTION_INVALID");
  const result = await appRequest(env, `/app/installations/${installationId}`, options);
  if (!isValidGithubInstallation(result, installationId)) throw new Error("GITHUB_INSTALLATION_SCOPE_INVALID");
  return { id: String(result.id), account: { login: result.account.login },
    repository_selection: result.repository_selection, permissions: result.permissions,
    suspended_at: result.suspended_at ?? null };
}

export async function createGithubInstallationToken(env, installationId, repository, options = {}) {
  if (!isValidGithubInstallationId(installationId) || typeof repository !== "string" ||
      !/^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})\/[A-Za-z0-9_.-]{1,100}$/.test(repository)) {
    throw new Error("GITHUB_CONNECTION_INVALID");
  }
  const result = await appRequest(env, `/app/installations/${installationId}/access_tokens`, {
    ...options, method: "POST", body: { repositories: [repository.split("/")[1]],
      permissions: { contents: "read", metadata: "read" } },
  });
  const expires = Date.parse(result?.expires_at);
  if (typeof result?.token !== "string" || result.token.length > 512 ||
      !Number.isFinite(expires) || expires <= Date.now() ||
      !hasGithubAppReadOnlyPermissions(result.permissions) ||
      !Array.isArray(result.repositories) || result.repositories.length !== 1 ||
      result.repositories[0]?.full_name?.toLowerCase() !== repository.toLowerCase()) {
    throw new Error("GITHUB_INSTALLATION_TOKEN_SCOPE_INVALID");
  }
  return { token: result.token, expires_at: Math.floor(expires / 1000) };
}

export async function listGithubInstallationRepositories(env, installationId, options = {}) {
  if (!isValidGithubInstallationId(installationId)) throw new Error("GITHUB_CONNECTION_INVALID");
  const minted = await appRequest(env, `/app/installations/${installationId}/access_tokens`, {
    ...options, method: "POST", missingInstallationAsUnavailable: true,
    body: { permissions: { contents: "read", metadata: "read" } },
  });
  const tokenExpires = Date.parse(minted?.expires_at);
  if (typeof minted?.token !== "string" || minted.token.length > 512 ||
      !Number.isFinite(tokenExpires) || tokenExpires <= Date.now() ||
      !hasGithubAppReadOnlyPermissions(minted.permissions)) {
    throw new Error("GITHUB_INSTALLATION_TOKEN_SCOPE_INVALID");
  }
  const repos = [];
  for (let page = 1; page <= MAX_GITHUB_REPOSITORY_PAGES_PER_INSTALLATION; page += 1) {
    const url = new URL(`${API_ORIGIN}/installation/repositories`);
    url.searchParams.set("per_page", String(REPOSITORY_PAGE_SIZE));
    url.searchParams.set("page", String(page));
    let response;
    try {
      response = await (options.fetchImpl || fetch)(url, { method: "GET", redirect: "error",
        headers: { accept: "application/vnd.github+json", authorization: `Bearer ${minted.token}`,
          "x-github-api-version": API_VERSION }, signal: AbortSignal.timeout(5_000) });
    } catch { throw new Error("GITHUB_APP_API_FAILED"); }
    const result = await githubJson(response);
    if (!Array.isArray(result?.repositories) || result.repositories.length > REPOSITORY_PAGE_SIZE ||
        !Number.isSafeInteger(result.total_count) || result.total_count > MAX_GITHUB_REPOSITORIES_PER_INSTALLATION) {
      throw new Error("GITHUB_APP_API_RESPONSE_INVALID");
    }
    for (const repo of result.repositories) {
      if (!Number.isSafeInteger(repo?.id) || repo.id < 1 ||
          typeof repo?.full_name !== "string" || !/^[A-Za-z0-9-]+\/[A-Za-z0-9_.-]+$/.test(repo.full_name) ||
          typeof repo.private !== "boolean" || typeof repo.default_branch !== "string") {
        throw new Error("GITHUB_APP_API_RESPONSE_INVALID");
      }
      repos.push({ id: String(repo.id), repository: repo.full_name.toLowerCase(),
        private: repo.private, default_branch: repo.default_branch });
    }
    if (repos.length >= result.total_count || result.repositories.length === 0) break;
  }
  return repos;
}
