import { sha256Hex } from "./sha256.js";
import { secureRandomBase64Url } from "./secure_random.js";
import { isCanonicalBase64Url } from "./base64url.js";

export const READ_SCOPE = "experiments:read";
export const EXECUTE_SCOPE = "experiments:execute";

export function validMcpOAuthOrigin(origin) {
  try {
    const url = new URL(origin);
    return url.protocol === "https:" && url.origin === origin && !url.username && !url.password;
  } catch { return false; }
}

export function canonicalMcpOAuthResource(origin) {
  if (!validMcpOAuthOrigin(origin)) throw new Error("MCP_OAUTH_ORIGIN_INVALID");
  return `${origin}/mcp`;
}

export function validMcpOAuthRedirectUri(value) {
  if (typeof value !== "string" || value.length > 2048 || value.includes("#")) return false;
  try {
    const uri = new URL(value);
    if (uri.username || uri.password || uri.hash || uri.href !== value ||
        ["code", "state", "error", "iss"].some((name) => uri.searchParams.has(name))) return false;
    if (uri.protocol === "https:") return true;
    return uri.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(uri.hostname);
  } catch { return false; }
}

export function validMcpOAuthClientId(value) {
  const prefix = "gpc_client_";
  return typeof value === "string" && value.startsWith(prefix) &&
    isCanonicalBase64Url(value.slice(prefix.length), 24);
}

export function mcpProtectedResourceMetadata(origin) {
  return { resource: canonicalMcpOAuthResource(origin), authorization_servers: [origin], bearer_methods_supported: ["header"],
    scopes_supported: [READ_SCOPE, EXECUTE_SCOPE] };
}

export function mcpAuthorizationServerMetadata(origin) {
  if (!validMcpOAuthOrigin(origin)) throw new Error("MCP_OAUTH_ORIGIN_INVALID");
  return { issuer: origin, authorization_endpoint: `${origin}/oauth/authorize`, token_endpoint: `${origin}/oauth/token`,
    registration_endpoint: `${origin}/oauth/register`, revocation_endpoint: `${origin}/oauth/revoke`,
    response_types_supported: ["code"], grant_types_supported: ["authorization_code", "refresh_token"],
    code_challenge_methods_supported: ["S256"], registration_endpoint_auth_methods_supported: ["none"],
    token_endpoint_auth_methods_supported: ["none"],
    scopes_supported: [READ_SCOPE, EXECUTE_SCOPE], client_id_metadata_document_supported: false };
}

/** Register an uncredentialed public MCP client under bounded per-IP and global quotas. */
export async function registerMcpOAuthClient(db, body, remoteAddress, now = Math.floor(Date.now() / 1000)) {
  const name = body?.client_name;
  const redirects = body?.redirect_uris;
  if (!db || !Number.isSafeInteger(now) || typeof name !== "string" || name.trim() !== name ||
      name.length < 1 || name.length > 100 || !Array.isArray(redirects) || redirects.length < 1 || redirects.length > 10 ||
      redirects.some((uri) => !validMcpOAuthRedirectUri(uri)) || new Set(redirects).size !== redirects.length ||
      (body.grant_types !== undefined && (!Array.isArray(body.grant_types) || body.grant_types.length < 1 ||
        !body.grant_types.includes("authorization_code") ||
        body.grant_types.some((grant) => !["authorization_code", "refresh_token"].includes(grant)))) ||
      (body.response_types !== undefined && (!Array.isArray(body.response_types) ||
        body.response_types.length !== 1 || body.response_types[0] !== "code")) ||
      (body.token_endpoint_auth_method !== undefined && body.token_endpoint_auth_method !== "none")) {
    throw new Error("MCP_OAUTH_CLIENT_METADATA_INVALID");
  }
  if (typeof remoteAddress !== "string" || remoteAddress.length < 1 || remoteAddress.length > 128) {
    throw new Error("MCP_OAUTH_REGISTRATION_RATE_LIMIT_UNAVAILABLE");
  }
  const ipHash = await sha256Hex(`gpu-control-mcp-client-registration:${remoteAddress}`);
  const day = new Date(now * 1000).toISOString().slice(0, 10);
  const globalHash = await sha256Hex("gpu-control-mcp-client-registration:global");
  const retentionDay = new Date((now - 30 * 24 * 60 * 60) * 1000).toISOString().slice(0, 10);
  let limit;
  try {
    await Promise.all([
      db.prepare("DELETE FROM mcp_oauth_registration_limits WHERE period_day<?").bind(retentionDay).run(),
      db.prepare("DELETE FROM mcp_oauth_authorization_requests WHERE expires_at<=?").bind(now).run(),
      db.prepare("DELETE FROM mcp_oauth_authorization_codes WHERE expires_at<=?").bind(now).run(),
      db.prepare("DELETE FROM mcp_oauth_tokens WHERE expires_at<=?").bind(now).run(),
    ]);
  } catch { throw new Error("MCP_OAUTH_REGISTRATION_STORAGE_UNAVAILABLE"); }
  try {
    limit = await db.prepare(`INSERT INTO mcp_oauth_registration_limits (ip_hash, period_day, registration_count)
      VALUES (?, ?, 1) ON CONFLICT(ip_hash, period_day) DO UPDATE SET registration_count=registration_count+1
      WHERE registration_count<10 RETURNING registration_count`).bind(ipHash, day).first();
  } catch { throw new Error("MCP_OAUTH_REGISTRATION_STORAGE_UNAVAILABLE"); }
  if (!limit) throw new Error("MCP_OAUTH_REGISTRATION_RATE_LIMITED");
  let globalLimit;
  try {
    globalLimit = await db.prepare(`INSERT INTO mcp_oauth_registration_limits (ip_hash, period_day, registration_count)
      VALUES (?, ?, 1) ON CONFLICT(ip_hash, period_day) DO UPDATE SET registration_count=registration_count+1
      WHERE registration_count<200 RETURNING registration_count`).bind(globalHash, day).first();
  } catch {
    await db.prepare(`UPDATE mcp_oauth_registration_limits SET registration_count=registration_count-1
      WHERE ip_hash=? AND period_day=? AND registration_count>1`).bind(ipHash, day).run();
    throw new Error("MCP_OAUTH_REGISTRATION_STORAGE_UNAVAILABLE");
  }
  if (!globalLimit) {
    await db.prepare(`UPDATE mcp_oauth_registration_limits SET registration_count=registration_count-1
      WHERE ip_hash=? AND period_day=? AND registration_count>1`).bind(ipHash, day).run();
    throw new Error("MCP_OAUTH_REGISTRATION_RATE_LIMITED");
  }
  const clientId = `gpc_client_${secureRandomBase64Url(24)}`;
  try {
    await db.prepare(`INSERT INTO mcp_oauth_clients (client_id, client_name, redirect_uris_json, created_at, revoked_at)
      VALUES (?, ?, ?, ?, NULL)`).bind(clientId, name, JSON.stringify(redirects), now).run();
  } catch { throw new Error("MCP_OAUTH_REGISTRATION_STORAGE_UNAVAILABLE"); }
  return { client_id: clientId, client_name: name, redirect_uris: redirects,
    grant_types: ["authorization_code", "refresh_token"], response_types: ["code"], token_endpoint_auth_method: "none" };
}
