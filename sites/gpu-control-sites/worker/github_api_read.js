import { readBoundedResponseBytes } from "./http_response_body.js";
import { parseJsonBytes } from "./json_codec.js";

const GITHUB_API_ORIGIN = "https://api.github.com";
const GITHUB_API_VERSION = "2022-11-28";

/** Read bounded GitHub API JSON without forwarding credentials across origins or redirects. */
export async function readGithubApiJson(url, {
  fetchImpl = fetch,
  installationToken = null,
  maxBytes,
  notFoundCode,
  rateLimitedCode = "TRAINING_GITHUB_RATE_LIMITED",
  requestFailedCode = "TRAINING_GITHUB_LOOKUP_FAILED",
  responseTooLargeCode = "TRAINING_GITHUB_RESPONSE_TOO_LARGE",
  responseInvalidCode = "TRAINING_GITHUB_RESPONSE_INVALID",
  invalidJsonCode = responseInvalidCode,
} = {}) {
  let target;
  try { target = new URL(url); }
  catch { throw new Error(requestFailedCode); }
  if (target.origin !== GITHUB_API_ORIGIN || target.username || target.password ||
      !Number.isSafeInteger(maxBytes) || maxBytes < 1 || typeof notFoundCode !== "string") {
    throw new Error(requestFailedCode);
  }

  let response;
  try {
    response = await fetchImpl(target.toString(), {
      method: "GET",
      redirect: "error",
      headers: {
        accept: "application/vnd.github+json",
        "x-github-api-version": GITHUB_API_VERSION,
        ...(installationToken ? { authorization: `Bearer ${installationToken}` } : {}),
      },
      signal: AbortSignal.timeout(5_000),
    });
  } catch {
    throw new Error(requestFailedCode);
  }

  if (response.status === 404) throw new Error(notFoundCode);
  if (response.status === 403 || response.status === 429) throw new Error(rateLimitedCode);
  if (!response.ok) throw new Error(requestFailedCode);

  const bytes = await readBoundedResponseBytes(response, {
    maxBytes,
    tooLargeCode: responseTooLargeCode,
    missingBodyCode: responseInvalidCode,
  });
  try {
    return parseJsonBytes(bytes);
  } catch {
    throw new Error(invalidJsonCode);
  }
}
