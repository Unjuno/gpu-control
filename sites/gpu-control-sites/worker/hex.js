/** Encode bytes as canonical lowercase hexadecimal. */
export function encodeHex(bytes) {
  if (!(bytes instanceof Uint8Array)) throw new TypeError("HEX_INPUT_INVALID");
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** Validate the canonical lowercase-hex representation of exactly byteLength bytes. */
export function isLowercaseHex(value, byteLength) {
  if (typeof value !== "string" || !Number.isSafeInteger(byteLength) || byteLength < 1 || byteLength > 4096 ||
      value.length !== byteLength * 2) return false;
  return /^[0-9a-f]+$/.test(value);
}

/** Unanchored regex source for embedding the same byte-length rule in a larger format. */
export function lowercaseHexFragment(byteLength) {
  if (!Number.isSafeInteger(byteLength) || byteLength < 1 || byteLength > 4096) {
    throw new TypeError("HEX_BYTE_LENGTH_INVALID");
  }
  return lowercaseHexDigitsFragment(byteLength * 2);
}

/** Unanchored regex source for a fixed count of lowercase hexadecimal digits. */
export function lowercaseHexDigitsFragment(digitLength) {
  if (!Number.isSafeInteger(digitLength) || digitLength < 1 || digitLength > 8192) {
    throw new TypeError("HEX_DIGIT_LENGTH_INVALID");
  }
  return `[0-9a-f]{${digitLength}}`;
}

/** JSON Schema pattern for the same canonical lowercase-hex byte representation. */
export function lowercaseHexPattern(byteLength) {
  return `^(?:${lowercaseHexFragment(byteLength)})(?![\\s\\S])`;
}
