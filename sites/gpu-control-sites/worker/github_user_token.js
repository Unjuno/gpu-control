const GITHUB_USER_ACCESS_TOKEN = /^ghu_[A-Za-z0-9_]{16,508}(?![\s\S])/;
const GITHUB_USER_REFRESH_TOKEN = /^ghr_[A-Za-z0-9_]{16,508}(?![\s\S])/;

export function isGithubUserAccessToken(value) {
  return typeof value === "string" && GITHUB_USER_ACCESS_TOKEN.test(value);
}

export function isGithubUserRefreshToken(value) {
  return typeof value === "string" && GITHUB_USER_REFRESH_TOKEN.test(value);
}
