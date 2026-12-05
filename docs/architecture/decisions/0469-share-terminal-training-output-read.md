# ADR 0469: Share terminal training-output reads

- Status: accepted
- Date: 2026-12-06
- Decision owners: Modal owner-training lifecycle maintainers

## Context

The Modal owner-training dispatcher checked success and retrieved checkpoint or
artifact chunks in two places: once for an already persisted terminal result,
and again for a terminal result returned by the current provider inspection.
The two copies could drift in output selection, readiness rules, or chunk
arguments.

## Decision

Use one `_read_terminal_output` function for checkpoint and artifact reads from
a result that has already passed cleanup validation. Keep the distinct paths
that obtain and persist terminal evidence; only the common output-read contract
is shared. Cover both a newly observed result and a replayed persisted result.

## Consequences

- Checkpoint and artifact readiness and chunk retrieval have one implementation
  in the owner-training lifecycle.
- Provider inspection, persisted-terminal recovery, and cleanup validation
  remain separate responsibilities.
- No run state, provider call, cleanup rule, or external contract changes.
