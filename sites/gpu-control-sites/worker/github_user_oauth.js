import { githubJson } from "./github_json.js";
import { isValidGithubOwnerLogin, parseGithubRepositoryApiPath } from "./github_repository_identity.js";
import { isValidPkceVerifier } from "./oauth_pkce.js";

const API_ORIGIN = "https://api.github.com";
const API_VERSION = "2022-11-28";

export function githubUserOAuthConfigured(env) {
  if (typeof env?.GITHUB_APP_CLIENT_ID !== "string" ||
      !/^[A-Za-z0-9_.-]{1,128}$/.test(env.GITHUB_APP_CLIENT_ID) ||
      typeof env?.GITHUB_APP_CLIENT_SECRET !== "string" ||
      env.GITHUB_APP_CLIENT_SECRET.length < 16 || env.GITHUB_APP_CLIENT_SECRET.length > 512 ||
      typeof env?.GITHUB_APP_OAUTH_CALLBACK_URL !== "string") return false;
  try {
    const callback = new URL(env.GITHUB_APP_OAUTH_CALLBACK_URL);
    return callback.protocol === "https:" && !callback.username && !callback.password &&
      !callback.search && !callback.hash && callback.pathname === "/github/oauth/callback";
  } catch { return false; }
}

export function githubUserOAuthClientSettings(env) {
  if (!githubUserOAuthConfigured(env)) return null;
  return { clientId: env.GITHUB_APP_CLIENT_ID, callbackUrl: env.GITHUB_APP_OAUTH_CALLBACK_URL };
}

export async function githubApiWithUserToken(path, token, fetchImpl, { notFoundCode } = {}) {
  const allowedUserPath = typeof path === "string" && (path === "/user" || path.startsWith("/user/"));
  const allowedRepositoryPath = parseGithubRepositoryApiPath(path) !== null;
  if (!(allowedUserPath || allowedRepositoryPath) || (allowedUserPath && path.includes("..")) ||
      typeof token !== "string" ||
      token.length > 512 || !/^ghu_[A-Za-z0-9_]{16,508}$/.test(token)) {
    throw new Error("GITHUB_USER_AUTHORIZATION_INVALID");
  }
  let response;
  try {
    response = await fetchImpl(`${API_ORIGIN}${path}`, { method: "GET", redirect: "error",
      headers: { accept: "application/vnd.github+json", authorization: `Bearer ${token}`,
        "x-github-api-version": API_VERSION }, signal: AbortSignal.timeout(5_000) });
  } catch { throw new Error("GITHUB_USER_AUTHORIZATION_FAILED"); }
  if (response.status === 401 || response.status === 403) throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED");
  if (allowedRepositoryPath && response.status === 404) throw new Error("GITHUB_REPOSITORY_NOT_SELECTED");
  if (response.status === 404 && typeof notFoundCode === "string") throw new Error(notFoundCode);
  return githubJson(response);
}

export async function readGithubOAuthIdentity(userToken, fetchImpl = fetch) {
  const user = await githubApiWithUserToken("/user", userToken, fetchImpl);
  if (!Number.isSafeInteger(user?.id) || user.id < 1 || !isValidGithubOwnerLogin(user.login)) {
    throw new Error("GITHUB_USER_IDENTITY_INVALID");
  }
  return { id: String(user.id), login: user.login };
}

export async function exchangeGithubOAuthCode(env, code, codeVerifier, options = {}) {
  if (!githubUserOAuthConfigured(env) || typeof code !== "string" ||
      !/^[A-Za-z0-9._-]{1,512}$/.test(code) || !isValidPkceVerifier(codeVerifier)) {
    throw new Error("GITHUB_USER_AUTHORIZATION_INVALID");
  }
  const fetchImpl = options.fetchImpl || fetch;
  let response;
  try {
    response = await fetchImpl("https://github.com/login/oauth/access_token", { method: "POST", redirect: "error",
      headers: { accept: "application/json", "content-type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ client_id: env.GITHUB_APP_CLIENT_ID,
        client_secret: env.GITHUB_APP_CLIENT_SECRET, code, redirect_uri: env.GITHUB_APP_OAUTH_CALLBACK_URL,
        code_verifier: codeVerifier }),
      signal: AbortSignal.timeout(5_000) });
  } catch { throw new Error("GITHUB_USER_AUTHORIZATION_FAILED"); }
  const result = await githubJson(response);
  if (typeof result.access_token !== "string" || !/^ghu_[A-Za-z0-9_]{16,508}$/.test(result.access_token) ||
      typeof result.refresh_token !== "string" || !/^ghr_[A-Za-z0-9_]{16,508}$/.test(result.refresh_token) ||
      result.token_type !== "bearer" || result.scope !== "" ||
      !Number.isSafeInteger(result.expires_in) || result.expires_in < 60 || result.expires_in > 28_800 ||
      !Number.isSafeInteger(result.refresh_token_expires_in) || result.refresh_token_expires_in < 60 ||
      result.refresh_token_expires_in > 15_897_600) {
    throw new Error("GITHUB_USER_AUTHORIZATION_FAILED");
  }
  return { access_token: result.access_token, refresh_token: result.refresh_token,
    access_expires_in: result.expires_in, refresh_expires_in: result.refresh_token_expires_in };
}

export async function refreshGithubOAuthToken(env, refreshToken, fetchImpl) {
  let response;
  try {
    response = await fetchImpl("https://github.com/login/oauth/access_token", { method: "POST", redirect: "error",
      headers: { accept: "application/json", "content-type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ client_id: env.GITHUB_APP_CLIENT_ID,
        client_secret: env.GITHUB_APP_CLIENT_SECRET, grant_type: "refresh_token", refresh_token: refreshToken }),
      signal: AbortSignal.timeout(5_000) });
  } catch { throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED"); }
  const result = await githubJson(response, {
    maxBytes: 16_384,
    requestFailedCode: "GITHUB_USER_AUTHORIZATION_REQUIRED",
    responseInvalidCode: "GITHUB_USER_AUTHORIZATION_REQUIRED",
  });
  if (typeof result.access_token !== "string" || !/^ghu_[A-Za-z0-9_]{16,508}$/.test(result.access_token) ||
      typeof result.refresh_token !== "string" || !/^ghr_[A-Za-z0-9_]{16,508}$/.test(result.refresh_token) ||
      result.token_type !== "bearer" || !Number.isSafeInteger(result.expires_in) ||
      result.expires_in < 60 || result.expires_in > 28_800 ||
      !Number.isSafeInteger(result.refresh_token_expires_in) || result.refresh_token_expires_in < 60 ||
      result.refresh_token_expires_in > 15_897_600) throw new Error("GITHUB_USER_AUTHORIZATION_REQUIRED");
  return result;
}
