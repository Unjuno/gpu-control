# ADR 0348: Give training cleanup-field normalization one Worker owner

## Status

Accepted

## Context

The Modal lifecycle accepted both canonical `cleanup_state` and historical
`cleanup`, rejecting unknown values and conflicting aliases. Sites Worker
training persistence, reconciliation, and historical-result projection each
interpreted those fields independently with truthy fallbacks. A conflicting
provider response could therefore be accepted at one boundary and rejected at
another, while empty or malformed aliases could be mistaken for a missing
field.

## Decision

`worker/training_cleanup_state.js` owns the Worker parser for both field names.
It reads the generated training cleanup vocabulary, defaults only when both
fields are absent, and rejects unknown values or disagreement. Training
observation/result persistence, provider reconciliation, and persisted-state
projection consume this function. The Modal Python adapter keeps its local
implementation because it is a separate runtime; both runtimes test against
the same `training-cleanup-state-cases.json` decision table.

## Consequences

- Conflicting cleanup evidence fails closed consistently before persistence,
  live projection, or historical-result recovery.
- Historical single-field `cleanup` records remain readable and are projected
  as canonical `cleanup_state`.
- Provider lifecycle states and D1's independent cleanup confirmation remain
  distinct; a provider claim still cannot prove resource cleanup.
- The Worker gains one focused module and a small number of explicit imports;
  the architecture graph and map record the measured change.
