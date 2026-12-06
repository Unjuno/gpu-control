# ADR 0326: Give training tool reconciliation one owner

## Status

Accepted

## Context

`training_tools.js` routed training operations and also orchestrated provider
status/cancellation polling, cleanup projection, persistence, and durable
response reconciliation. Those lifecycle rules are shared product behavior,
not tool dispatch. Keeping them in the router made the entry point broad and
allowed status handling to become coupled to unrelated prepare, submit, and
source operations.

## Decision

`training_tools.js` remains the public operation router. The new
`training_tool_reconciliation.js` owns status/cancel provider calls, cleanup
projection, persistence, and reconciliation against durable run state. It
consumes the direct state projection and provider observation owners. Existing
MCP response shapes, provider lifecycle semantics, cleanup gates, and
compare-and-swap persistence remain unchanged. The Worker architecture guard
requires the router to delegate status and cancellation to this module and
prevents the router from importing provider lifecycle persistence policy.

## Consequences

- Status and cancellation lifecycle behavior has one feature owner.
- The tool router becomes a narrow dispatch boundary.
- Provider polling and durable recovery can evolve without entangling unrelated
  training operations.
- Existing callers and response contracts remain stable.
