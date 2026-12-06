# ADR 0470: Centralize confirmed training-terminal persistence

- Status: accepted
- Date: 2026-12-06
- Decision owners: Modal owner-training lifecycle maintainers

## Context

The owner-training lifecycle persisted cleanup-confirmed terminal evidence in
three paths: cancelled source staging, provider cancellation, and provider
inspection. Each path separately normalized cleanup fields and wrote the
terminal run record. Keeping this safety-sensitive transition duplicated made
it possible for one path to persist a terminal result without enforcing the
same cleanup and state checks.

## Decision

Use `_persist_confirmed_terminal` as the only helper that writes a terminal
owner-training record. It accepts only generated terminal states, requires
confirmed cleanup, canonicalizes the cleanup field, and allows cancellation
paths to narrow the accepted state to `cancelled`. Provider inspection retains
its distinct behavior when the helper rejects an unconfirmed or invalid
result.

## Consequences

- All owner-training terminal writes share one validation and persistence
  boundary.
- Cancellation cannot convert a different provider terminal state into a
  cancelled result.
- Cleanup-unconfirmed provider observations remain observable and are not
  persisted as terminal.
- Provider observation, cancellation recovery, and public result projection
  remain distinct responsibilities.
