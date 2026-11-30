import { readBoundedResponseBytes } from "./http_response_body.js";

export async function githubJson(response) {
  if (!response.ok || response.status >= 300) throw new Error("GITHUB_APP_API_FAILED");
  const bytes = await readBoundedResponseBytes(response, {
    maxBytes: 32_768,
    tooLargeCode: "GITHUB_APP_API_RESPONSE_INVALID",
    missingBodyCode: "GITHUB_APP_API_RESPONSE_INVALID",
  });
  try { return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes)); }
  catch { throw new Error("GITHUB_APP_API_RESPONSE_INVALID"); }
}
