# ADR 0347: Keep the GitHub connection-required explanation canonical

## Status

Accepted

## Context

The owner-facing `github_connection_status` and `github_repositories` tools
used the same explanation when GPU Control had no owner-bound GitHub
connection. The duplicate literals could drift and tell an owner different
things about the same persisted state. This is especially confusing when GitHub
App installation scope has been selected but the separate owner-bound OAuth
callback has not completed.

## Decision

`github_tools.js` defines one private `GITHUB_CONNECTION_REQUIRED_SUMMARY`
constant. Both tools use it for the same `GITHUB_CONNECTION_REQUIRED` state.
The owner-connections integration test asserts their summaries remain equal.
Distinct setup failures and successful connection summaries remain separate.

## Consequences

- The two tools give the owner one consistent next step for this state.
- No MCP schema, machine-readable state, authorization behavior, or persisted
  data changes.
- A test protects the shared user-facing contract from wording drift.
