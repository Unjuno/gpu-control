# ADR 0121: Gateway Sites delegation HTTP route

- **Status:** Accepted
- **Date:** 2026-12-01
- **Scope:** signed Sites-to-Gateway tool invocation HTTP adapter

## Decision

`gpu_gateway.sites_http.create_sites_router` owns the internal
`/internal/sites/v1/tools/{name}` endpoint. It reads the bounded raw JSON body
and decoded payload through `RequestBodyReader`, delegates signature and
replay checks to `sites_delegation.verify_and_claim`, binds submit
authorization through `consume_submit_authorization`, and invokes the existing
experiment API facade.

`sites_delegation.py` remains the authority for signature verification,
durable nonce claims, principal projection, and exact-plan submit authorization.
The HTTP router does not reproduce those security policies.

## Rationale

The signed Sites request path crossed HTTP decoding, request authentication,
submit authorization, principal mapping, and tool dispatch inside the general
application factory. A focused router makes this trust-boundary adapter
discoverable while preserving the separate owners of cryptographic and
database-backed policy.

## Consequences

- The route path and signed-byte verification flow remain unchanged.
- Application composition only mounts the Sites router; the adapter owns the
  ordered request-to-tool flow.
- An architecture contract prevents the route from returning to `app.py` or
  being declared more than once in its router module.
- This boundary does not make repository or signed payload content trusted as
  instructions; dispatch still follows the authenticated tool contract.

## Verification

The full Gateway suite passes (600 passed, 26 skipped), as do all 29 Python
package-boundary tests, compilation, acyclicity and `git diff --check`. The
Gateway graph contains 57 implementation modules and 163 explicit runtime
edges, with no cycle. Source `ad07e5c1ef42501a89cb412467f11893b633fa98` is
pushed to PR #72. Exact-head checks pass: CI `46499826537`, Project bridge
`46499825529`, and Gateway contracts `46499825735`. This is source verification,
not deployment or provider-execution evidence.
