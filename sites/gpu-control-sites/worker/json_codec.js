/** Parse JSON text without imposing a domain-specific shape or error policy. */
export function parseJsonText(text) {
  return JSON.parse(text);
}

/** Decode UTF-8 strictly while preserving the platform decoder error. */
export function decodeUtf8Bytes(bytes) {
  return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
}

/** Decode UTF-8 bytes strictly, then parse JSON while preserving native errors. */
export function parseJsonBytes(bytes) {
  return parseJsonText(decodeUtf8Bytes(bytes));
}
