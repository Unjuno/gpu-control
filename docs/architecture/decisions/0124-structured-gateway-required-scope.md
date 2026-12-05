# ADR 0124: Carry required OAuth scope as structured Gateway error data

- **Status:** Accepted
- **Date:** 2026-12-01
- **Context:** The shared HTTP error handler built an OAuth `WWW-Authenticate`
  scope parameter by parsing the human-readable `GatewayError.message` prefix
  `Required scope: `. Presentation text had become an implicit protocol field:
  wording changes could silently remove or corrupt the authorization hint.
- **Decision:** Add optional `required_scope` metadata to `GatewayError`; the
  principal authorization guard supplies it for `insufficient_scope`, and HTTP
  challenge projection reads the metadata. Keep the existing code, status,
  message and JSON body unchanged. MCP's tool-specific linking challenge keeps
  deriving its scope from the tool contract, because it must identify the
  permission needed for that particular tool call.
- **Consequences:** Human-readable error text and OAuth challenge construction
  are independent. A regression verifies a changed message still yields the
  structured scope. No route, token, or persisted format changes.
