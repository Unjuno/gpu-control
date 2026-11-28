/** Encode bytes using unpadded RFC 4648 base64url. */
export function encodeBase64Url(bytes) {
  if (!(bytes instanceof Uint8Array)) throw new TypeError("BASE64URL_INPUT_INVALID");
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/g, "");
}

/** Decode only the unpadded URL-safe alphabet; callers own boundary errors. */
export function decodeBase64Url(value) {
  if (typeof value !== "string" || !/^[A-Za-z0-9_-]*$/.test(value)) {
    throw new TypeError("BASE64URL_INPUT_INVALID");
  }
  const base64 = value.replaceAll("-", "+").replaceAll("_", "/");
  try {
    return Uint8Array.from(atob(base64 + "=".repeat((4 - base64.length % 4) % 4)),
      (character) => character.charCodeAt(0));
  } catch {
    throw new TypeError("BASE64URL_INPUT_INVALID");
  }
}
