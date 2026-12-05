# ADR 0474: Centralize missing-backend result construction

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** Gateway failure records for a provider backend that is absent.

## Context

Submission and recovery paths built the same schema-versioned failure record
through `Worker._missing_backend_result`. This made pure result construction
look like a Worker capability and coupled two lifecycle modules to a private
method. The Worker module also appeared to own shared schema-version
validation even though that rule already has a shared core owner.

## Decision

`worker_terminal_record.missing_backend_result` is the single pure builder for
the version-appropriate missing-backend result. Submission and recovery call
it directly alongside the terminal normalizer. `Worker` retains orchestration,
database persistence, and lease lifecycle; it no longer exposes this private
builder or imports schema-version validation.

## Consequences

- One builder serves every submission and recovery branch.
- Internal callers depend on the result-contract owner rather than a private
  Worker method.
- Version validation remains owned by `gpu_control.object_contracts`.
- The architecture guards enforce the import owner and direct call sites.
- Gateway graph count increases by one import edge; no module is added.

Existing worker failure, recovery, and persistence tests cover the generated
record behavior. The complete root Python suite and Gateway suite pass locally;
exact-head CI remains the release authority.
