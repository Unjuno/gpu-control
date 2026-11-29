import { encodeBase64Url } from "./base64url.js";

const MAX_RANDOM_BYTES = 65_536;

/** Generate cryptographically secure bytes within Web Crypto's per-call limit. */
export function secureRandomBytes(byteLength) {
  if (!Number.isSafeInteger(byteLength) || byteLength < 1 || byteLength > MAX_RANDOM_BYTES) {
    throw new RangeError("SECURE_RANDOM_LENGTH_INVALID");
  }
  return crypto.getRandomValues(new Uint8Array(byteLength));
}

/** Return cryptographically secure bytes in canonical lowercase hexadecimal. */
export function secureRandomHex(byteLength) {
  return [...secureRandomBytes(byteLength)]
    .map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** Return cryptographically secure bytes in unpadded RFC 4648 base64url. */
export function secureRandomBase64Url(byteLength) {
  return encodeBase64Url(secureRandomBytes(byteLength));
}
