# ADR 0460: Isolate the worker heartbeat read

- Status: accepted
- Date: 2026-12-06
- Decision owners: Gateway experiment-list maintainers

## Context

The cursor-paginated `experiment_list` read model called the legacy
`ExperimentService.list` projection only to obtain `worker_last_seen_at`.
That projection also queried and verified up to 50 runs, introducing a second
run read and coupling two list contracts with different pagination and response
shapes.

## Decision

Expose an owner-scoped `ExperimentService.worker_heartbeat` read and use it from
the paginated read model. Keep `ExperimentService.list` unchanged for its
existing legacy caller and response contract. The heartbeat remains part of
the paginated response; run ordering, fields, cursor semantics, and ownership
checks are unchanged.

An architecture test prevents the paginated read model from calling the legacy
list projection, and an integration test verifies the heartbeat is preserved
without loading that projection.

## Consequences

- The cursor-paginated read model no longer loads an unrelated 50-run page or
  revalidates candidate receipts just to include worker health.
- The compatibility list route and paginated agent route retain their distinct
  contracts.
- The heartbeat query has one explicit service entry point for focused reads.
