# ADR 0130: separate local owner authentication from OAuth protocol

- **Status:** Implemented in PR #72 candidate
- **Date:** 2026-12-01
- **Decision owners:** Gateway maintainers

## Context

`LocalOAuth` owned two related but separately changing responsibilities: the
single human owner's password bootstrap, login throttling and browser sessions;
and the OAuth authorization server's public-client registration, consent,
authorization codes, PKCE, access/refresh tokens, rotation and revocation.
The HTTP layer also reached into `LocalOAuth` for browser-session validation.
That mixed the owner's login lifecycle with the protocol consumed by MCP
clients and made the route owner ambiguous.

## Decision

Give `LocalOwnerAuth` ownership of bootstrap, password authentication, login
admission, and browser sessions. Keep `LocalOAuth` responsible for public
OAuth-client registration, consent, code exchange, token lifecycle and
discovery. Store opaque-token hashes through the shared
`digest_opaque_token` function in `opaque_token.py`. `Auth` composes these
owners in local mode; the HTTP router calls the owner-session contract for
browser authentication and the OAuth contract for protocol routes. External
OIDC continues to use its existing resource-server path.

Keep the existing tables in `oauth_schema.py` as the schema authority. This
change introduces no migration and changes no URL, cookie, token, persisted
field, response, timeout, or authorization rule. Do not retain login/session
methods on `LocalOAuth` as forwarding aliases; current internal callers have
been migrated to the owner that implements the behavior.

## Consequences

- Password and browser-session changes can be reviewed separately from MCP
  OAuth registration and grant changes.
- `Auth` is the explicit composition boundary for both local-auth modules.
- The architecture guard protects which responsibilities each module owns.
- The separation does not change the public OAuth or local browser contract.

## Evidence

The Gateway suite passes (607 passed, 26 skipped); the repository package and
dependency-boundary suite passes (30); Python compilation and
`git diff --check` pass. The Gateway implementation graph is acyclic at 64
modules and 184 explicit edges. Source commit `fa623e2c` is pushed to PR #72.
No provider, credential, budget, admission, deployment, or experiment state
changed.
