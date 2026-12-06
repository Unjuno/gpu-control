# ADR 0108: separate Sites MCP OAuth client registration

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

`mcp_oauth.js` combined public dynamic-client registration and discovery
metadata with authorization consent, GitHub login binding, PKCE authorization
codes, token issuance/rotation, revocation, and bearer authentication. Client
registration also owned separate per-IP/global quotas and client redirect
identity validation, which are a distinct lifecycle from user authorization.

## Decision

Move public client metadata validation, redirect and client-ID contracts,
registration quotas and persistence, and OAuth discovery metadata into
`mcp_oauth_client_registry.js`. Keep consent, owner authentication, PKCE code
exchange, refresh-token rotation, revocation, and access-token authentication
in `mcp_oauth.js`. Migrate routes and tests to the new owner; do not retain
unused forwarding exports. Add an architecture check that prevents the token
protocol from mutating the client registry or its registration-quota table.

## Consequences

- Client enrollment and owner authorization have distinct persistence owners.
- Registration limits and redirect constraints are auditable at one boundary.
- Existing endpoint paths, database rows, OAuth metadata, and token behavior
  remain unchanged.
- Exact-head tests cover the moved registration and protocol behavior.
- This is a source refactor only; it does not deploy Sites or alter credentials.
