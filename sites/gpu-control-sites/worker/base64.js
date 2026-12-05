const PADDED_BASE64 = /^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?(?![\s\S])/;

/** Decode one exact RFC 4648 standard-Base64 value; return null for malformed text. */
export function decodePaddedBase64(value) {
  if (typeof value !== "string" || !PADDED_BASE64.test(value)) return null;
  try {
    return Uint8Array.from(atob(value), (character) => character.charCodeAt(0));
  } catch {
    return null;
  }
}
