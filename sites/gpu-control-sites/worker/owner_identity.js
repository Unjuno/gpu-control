// Sites uses the authenticated MCP subject as the durable owner key. Keep its
// accepted syntax in one place so provider integrations cannot drift.
export function isValidOwnerId(owner) {
  return typeof owner === "string" && /^[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}$/.test(owner);
}
