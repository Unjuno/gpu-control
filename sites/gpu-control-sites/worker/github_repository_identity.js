const OWNER_LOGIN_PATTERN = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$/;
const REPOSITORY_NAME_PATTERN = /^[A-Za-z0-9_.-]{1,100}$/;

/** Parse a GitHub owner/repository identifier without accepting path syntax. */
export function parseGithubRepositoryIdentity(value) {
  if (typeof value !== "string") return null;
  const parts = value.split("/");
  if (parts.length !== 2 || !isValidGithubOwnerLogin(parts[0]) ||
      !isValidGithubRepositoryName(parts[1]) || parts[1] === "." || parts[1] === "..") return null;
  return { owner: parts[0], name: parts[1], fullName: `${parts[0]}/${parts[1]}` };
}

export function isValidGithubOwnerLogin(value) {
  return typeof value === "string" && OWNER_LOGIN_PATTERN.test(value);
}

export function isValidGithubRepositoryName(value) {
  return typeof value === "string" && REPOSITORY_NAME_PATTERN.test(value) &&
    value !== "." && value !== "..";
}

export function isValidGithubRepositoryFullName(value) {
  return parseGithubRepositoryIdentity(value) !== null;
}

/** Accept only the exact repository metadata route used with a linked user token. */
export function parseGithubRepositoryApiPath(value) {
  if (typeof value !== "string") return null;
  const prefix = "/repos/";
  if (!value.startsWith(prefix)) return null;
  const repository = parseGithubRepositoryIdentity(value.slice(prefix.length));
  return repository ? { ...repository, path: value } : null;
}
