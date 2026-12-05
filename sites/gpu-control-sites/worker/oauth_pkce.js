import { encodeBase64Url } from "./base64url.js";
import { sha256Bytes } from "./sha256.js";

/** Derive the S256 PKCE challenge from verifier text using the shared codecs. */
export async function createPkceS256Challenge(verifier) {
  if (typeof verifier !== "string" || verifier.length < 43 || verifier.length > 128 ||
      !/^[A-Za-z0-9._~-]+$/.test(verifier)) {
    throw new TypeError("PKCE_VERIFIER_INVALID");
  }
  return encodeBase64Url(await sha256Bytes(verifier));
}
