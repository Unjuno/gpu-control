import { authenticateMcpAccessToken, EXECUTE_SCOPE, READ_SCOPE } from "./mcp_oauth.js";
import { isCanonicalBase64Url } from "./base64url.js";

export function sitesOwnerFromRequest(request, env) {
  const id = request.headers.get("oai-authenticated-user-id");
  if (!id || id.length > 256) return null;
  return isMcpOwnerAllowed(id, env) ? id : null;
}

export function isMcpOwnerAllowed(owner, env) {
  if (typeof owner !== "string" || owner.length > 256) return false;
  return configuredMcpOwners(env).has(owner);
}

export function mcpOwnerAllowlistStatus(env) {
  const owners = configuredMcpOwners(env);
  return {
    configured: owners.size > 0,
    allowed_owner_count: owners.size,
    scope: owners.size === 1 ? "single_owner" : "closed",
  };
}

function configuredMcpOwners(env) {
  const configured = typeof env?.GPU_CONTROL_ALLOWED_USER_IDS === "string"
    ? env.GPU_CONTROL_ALLOWED_USER_IDS.split(",").map((value) => value.trim()).filter(Boolean)
    : [];
  const owners = new Set(configured);
  // This control plane holds provider credentials and budgets for one person.
  // A multi-owner setting would let another Sites/OAuth identity spend them.
  // Fail closed until per-owner provider credentials and budgets exist.
  return owners.size === 1 ? owners : new Set();
}

export function sitesPlatformIdentityPresent(request) {
  return Boolean(request.headers.get("oai-authenticated-user-id"));
}

export async function authenticateMcpPrincipal(request, env) {
  const authorization = request.headers.get("authorization");
  if (authorization !== null) {
    const prefix = "Bearer gpc_at_";
    if (!authorization.startsWith(prefix) || !env.DB ||
        !isCanonicalBase64Url(authorization.slice(prefix.length), 32)) return null;
    const token = authorization.slice("Bearer ".length);
    const principal = await authenticateMcpAccessToken(env.DB, token, `${new URL(request.url).origin}/mcp`);
    if (!principal) return null;
    return isMcpOwnerAllowed(principal.owner_id, env) ? principal : { denied: "forbidden" };
  }
  if (sitesPlatformIdentityPresent(request)) {
    const owner = sitesOwnerFromRequest(request, env);
    return owner ? { owner_id: owner, auth_method: "chatgpt_sites", scopes: [READ_SCOPE, EXECUTE_SCOPE] }
      : { denied: "forbidden" };
  }
  return null;
}

export function mcpAuthorizationChallenge(request, { error = null, scope = READ_SCOPE } = {}) {
  const resourceMetadata = `${new URL(request.url).origin}/.well-known/oauth-protected-resource`;
  const challenge = [`Bearer resource_metadata="${resourceMetadata}"`, `scope="${scope}"`];
  if (error) challenge.push(`error="${error}"`);
  return new Response(null, { status: ["insufficient_scope", "forbidden"].includes(error) ? 403 : 401, headers: {
    "www-authenticate": challenge.join(", "), "cache-control": "no-store", "content-length": "0",
  } });
}
