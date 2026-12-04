# ADR 0122: Gateway browser tool HTTP router

- **Status:** Accepted
- **Date:** 2026-12-01
- **Scope:** authenticated browser-console tool discovery, invocation and approval routes

## Decision

`gpu_gateway.tools_http.create_tools_router` owns the Gateway browser console's
`GET /api/tools`, `POST /api/tools/{name}`, and `POST /api/approvals/{run_id}`
HTTP endpoints. The router delegates identity and scope enforcement to `Auth`,
bounded request decoding to `RequestBodyReader`, and tool/approval operations
to `ExperimentService`.

The `protocol.tools` registry remains the source for tool discovery, and the
separate MCP transport continues to own `/mcp`. These routes are retained
because `gateway/gpu_gateway/static/app.js` calls them.

## Rationale

The local browser console uses a small authenticated HTTP API distinct from the
MCP transport. Keeping its discovery, invocation, and exact-plan approval
routes together makes the UI contract explicit without inventing a second
protocol implementation or removing a live caller.

## Consequences

- Existing paths, browser-only approval requirement, authentication behavior,
  JSON validation, and service calls remain unchanged.
- Application composition mounts this router rather than implementing its
  handlers.
- An AST architecture test requires these paths to be owned by the dedicated
  router and absent from `app.py`.

## Verification

The Gateway suite passes (601 passed, 26 skipped), all 29 Python
package-boundary tests pass, compilation and whitespace validation pass, and
the Gateway graph is acyclic at 58 implementation modules / 166 runtime edges.
Source `1efc407013605880be2b5c8e8a805c209d4f1c9e` is pushed to PR #72. Exact
head checks pass: CI `46500828939`, Gateway contracts `46500828980`, and Project
bridge `46500829074`. This is source validation, not deployment or provider
execution evidence.
