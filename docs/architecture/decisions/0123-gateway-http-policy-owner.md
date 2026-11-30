# ADR 0123: Give shared Gateway HTTP policies one owner

- **Status:** Accepted
- **Date:** 2026-12-01
- **Context:** `gpu_gateway.app.create_app` mixed application composition with
  cross-route security headers, no-store policy, SQLAlchemy failure mapping,
  and OAuth protected-resource challenges for `GatewayError`. These policies
  apply across the application and are not owned by an individual route.
- **Decision:** Install these policies through
  `gpu_gateway.http_policy.install_http_policies`. Keep route ownership and
  business error meaning in their existing modules. Preserve the response
  bodies, status codes, cache rules, security headers, and authentication
  challenge behavior.
- **Consequences:** `app.py` composes one shared policy owner rather than
  defining framework middleware and handlers inline. Focused HTTP tests verify
  the database-safe response and OAuth challenge, and an architecture test
  guards the composition boundary. No public route or persisted contract
  changes.
