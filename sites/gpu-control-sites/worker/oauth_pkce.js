import { encodeBase64Url } from "./base64url.js";
import { sha256Bytes } from "./sha256.js";

/** Validate RFC 7636's unreserved verifier text and length contract. */
export function isValidPkceVerifier(verifier) {
  return typeof verifier === "string" && verifier.length >= 43 && verifier.length <= 128 &&
    /^[A-Za-z0-9._~-]+$/.test(verifier);
}

/** Derive the S256 PKCE challenge from verifier text using the shared codecs. */
export async function createPkceS256Challenge(verifier) {
  if (!isValidPkceVerifier(verifier)) {
    throw new TypeError("PKCE_VERIFIER_INVALID");
  }
  return encodeBase64Url(await sha256Bytes(verifier));
}
