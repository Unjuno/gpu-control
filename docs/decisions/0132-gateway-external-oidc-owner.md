# ADR 0132: give external OIDC its own Gateway owner

- **Status:** Implemented in PR #72 candidate
- **Date:** 2026-12-01
- **Decision owners:** Gateway maintainers

## Context

`gpu_gateway.auth.Auth` composed local owner authentication and local OAuth,
but also implemented the external OIDC path: bounded token/JWKS HTTP reads,
JWK-backed JWT verification, browser PKCE setup and callback, and encrypted
browser sessions. These are a distinct authentication mode with remote
trust-boundary behavior and should not be mixed into the local-mode facade.
The browser session and OIDC login-state cookie names were also declared in
different modules, with the session name repeated in the callback.

## Decision

- `ExternalOIDC` owns bounded OAuth JSON parsing, bounded JWKS retrieval,
  configured-issuer JWT validation, owner allowlisting, browser PKCE exchange,
  encrypted external sessions, and OIDC login/callback.
- `Auth` composes `ExternalOIDC`, `LocalOwnerAuth`, and `LocalOAuth`, and keeps
  request-level origin, CSRF, bearer, and mode selection behavior.
- `auth_cookies.py` owns the two browser cookie names used by these owners.
- Migrate all Gateway callers and tests to these owners; do not retain
  low-level OIDC aliases or duplicate cookie literals in the facade/routes.

## Consequences

- Local authentication and external issuer trust are separately navigable and
  can evolve behind focused contracts.
- The authentication facade no longer imports HTTP, JWT, or cookie-encryption
  implementations.
- Existing issuer/audience/algorithm/allowlist rules, bounded response reads,
  PKCE/state/nonce checks, cookies, URLs, and error behavior stay unchanged.
- OIDC behavior remains in the legacy Gateway service; this refactor does not
  claim that the legacy service is deployed or part of the current Sites path.

## Evidence

Gateway and repository package-boundary suites pass (638 passed, 26 skipped);
the Gateway graph is acyclic at 66 modules / 192 explicit edges. Compileall
and `git diff --check` pass. Exact-head hosted CI remains the publication gate.
