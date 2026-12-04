import { readBoundedResponseBytes } from "./http_response_body.js";
import { parseJsonBytes } from "./json_codec.js";

export async function githubJson(response, {
  maxBytes = 32_768,
  requestFailedCode = "GITHUB_APP_API_FAILED",
  responseInvalidCode = "GITHUB_APP_API_RESPONSE_INVALID",
} = {}) {
  if (!response.ok || response.status >= 300) throw new Error(requestFailedCode);
  const bytes = await readBoundedResponseBytes(response, {
    maxBytes,
    tooLargeCode: responseInvalidCode,
    missingBodyCode: responseInvalidCode,
  });
  try { return parseJsonBytes(bytes); }
  catch { throw new Error(responseInvalidCode); }
}
