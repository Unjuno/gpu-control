# ADR 0223: Keep GitHub App capabilities with their domain owners

- **Status:** Accepted
- **Date:** 2026-12-03
- **Context:** `github_app_connection.js` orchestrates GitHub installation
  linking and owner-scoped repository access, but it also re-exported JWT,
  Installation API, user identity, and token-vault helpers. OAuth routes,
  MCP OAuth, and tests imported those capabilities through the orchestration
  module, hiding their actual owners and creating a convenience facade with no
  independent policy.

## Decision

- Keep connection state, token refresh orchestration, installation/user
  intersection, and exact repository read-token selection in
  `github_app_connection.js`.
- Import App JWT signing from `github_app_jwt.js`, Installation API operations
  from `github_app_installation_api.js`, GitHub user identity reads from
  `github_user_oauth.js`, and token-storage readiness from
  `github_user_token_vault.js` at their call sites.
- Remove the connection module's re-exports of these lower-level helpers.
- Preserve the public behavior of OAuth routes, exact repository access,
  all-repository installations, selected-repository installations, and
  one-repository read-token scope.
- Guard these module ownership boundaries in the Worker architecture check.

## Consequences

- A caller's imports reveal which security capability it uses; it no longer
  depends on an unrelated orchestration facade.
- The connection module remains the authority for composition rather than
  becoming a second public API for lower-level security primitives.
- No external interface, GitHub grant, migration, deployment, or runtime
  permission changes.
