# ADR 0477: Expose prepared-run persistence as a service API

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** shared persistence for all experiment preparation routes.

## Context

The prepare use cases in `experiment_plan_admission.py` call
`ExperimentService._persist_prepared_run`. That operation is the single
authority for idempotency, open-request limits, and atomic prepared-run
storage. Calling it from another module with a private name made a deliberate
service boundary look like an unsupported implementation detail.

## Decision

Expose the existing method as `ExperimentService.persist_prepared_run` and
migrate its existing callers. Keep the transaction, idempotency, capacity
limit, and insertion logic together in this single owner. No second persistence
path is added.

## Consequences

- The shared prepare operation is an explicit internal service contract.
- Preparation routes continue to use one persistence implementation.
- Atomic locking, idempotent replay, public projection, and error behavior are
  unchanged.
- The architecture guard continues to ensure callers delegate rather than
  persist directly.
- No schema or external MCP contract changes.

The complete Gateway and root Python suites and architecture guard pass
locally. Exact-head CI remains authoritative.
