# ADR 0120: Gateway authentication HTTP router

- **Status:** Accepted
- **Date:** 2026-12-01
- **Scope:** Gateway session, login, setup, protected-resource metadata and local OAuth HTTP routes

## Decision

`gpu_gateway.auth_http.create_auth_router` owns the Gateway's browser-session,
login/setup, OAuth discovery, dynamic client registration, authorization,
token, revocation, and protected-resource metadata routes. It also owns the
session read and logout endpoints. `app.py` composes the router and retains
application-wide middleware, configuration/readiness handling, and unrelated
Gateway routes.

The router delegates identity and OAuth protocol decisions to `Auth` and
`Auth.local`, and request decoding to the shared `RequestBodyReader`. It does
not implement another authentication protocol or request parser.

## Rationale

The authentication and OAuth HTTP handlers were nested inside application
composition alongside health, tools, MCP, and Sites delegation. Moving the
cohesive route boundary gives the login, consent, token, and browser-session
HTTP contract one discoverable owner without changing the protocol or its
public paths.

## Consequences

- Existing methods, paths, status codes, headers, redirects, and response
  bodies remain covered by the OAuth and HTTP-auth contract tests.
- Authentication routes keep the same readiness callback and shared bounded
  request reader as other Gateway routes.
- An architecture test requires every authentication/OAuth path to be declared
  only by this router owner.
- OAuth protocol and credential policy remain owned by `Auth`; the router is
  only the HTTP adapter.

## Verification

The full Gateway suite passes (599 passed, 26 skipped), as do the Python
package-boundary tests, compilation, and `git diff --check`. The Gateway graph
is acyclic at 56 implementation modules and 161 explicit runtime edges.
Source `f7433e150fd23ae0e8c597d30295e03c95db40a0` is pushed to PR #72. Exact
head checks pass: CI `46498729491`, Project bridge `46498730065`, and Gateway
contracts `46498729563`. This is source verification, not deployment or
provider-execution evidence.
