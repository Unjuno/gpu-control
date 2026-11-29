/** Encode bytes as canonical lowercase hexadecimal. */
export function encodeHex(bytes) {
  if (!(bytes instanceof Uint8Array)) throw new TypeError("HEX_INPUT_INVALID");
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}
