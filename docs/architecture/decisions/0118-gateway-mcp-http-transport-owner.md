# ADR 0118: Gateway MCP HTTP transport owner

- **Status:** Accepted
- **Date:** 2026-12-01
- **Scope:** Gateway Streamable HTTP `/mcp` endpoint

## Decision

`gpu_gateway.mcp_transport.handle_mcp_request` owns the HTTP-to-MCP boundary:
origin and method checks, required response negotiation, bounded body parsing
error mapping, bearer authentication, ChatGPT tool-linking authentication
challenges, protocol header validation, JSON-RPC dispatch, and response
projection. `gpu_gateway.app` retains route registration and supplies the
already configured service, authenticator, settings and body parser.

## Rationale

The application module should compose HTTP routes, not also implement an MCP
transport state machine. Keeping that state machine in one module makes the
security-sensitive order visible and gives its protocol boundary a single
owner while retaining the existing `protocol.py` as the JSON-RPC/tool
contract owner.

## Consequences

- The route calls one transport handler after the normal Gateway readiness
  guard.
- MCP-specific HTTP and authentication response logic lives in
  `mcp_transport.py`; JSON-RPC operation semantics remain in `protocol.py`.
- No old helper facade remains in `app.py`; the helper was private and had no
  external import contract.
- The exact request ordering, response bodies, status codes and bearer-only
  boundary remain covered by the Gateway HTTP and OAuth integration tests.

## Verification

The full Gateway suite, package-boundary acyclicity and dependency-direction
checks, compilation, and `git diff --check` pass at source
`bc03fd892a642485373a5cd005025f4b09527430`. Exact-head checks pass: CI
`46495952247`, Project bridge `46495952260`, and Gateway contracts
`46495952291`. This validates source contracts; it does not claim deployment
or live ChatGPT connectivity.
