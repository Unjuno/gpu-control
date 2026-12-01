// Generated from contracts/namespace-name.json.
export const NAMESPACE_NAME_SCHEMA_PATTERN = "^(?:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)(?![\\s\\S])";
export const NAMESPACE_NAME_PATTERN = "^(?:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)(?![\\s\\S])";
const NAMESPACE_NAME_RE = new RegExp(NAMESPACE_NAME_PATTERN);
export function isNamespaceName(value) { return typeof value === "string" && NAMESPACE_NAME_RE.test(value); }
