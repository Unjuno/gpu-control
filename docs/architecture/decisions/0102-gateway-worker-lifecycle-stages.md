# ADR 0102: give Gateway worker lifecycle stages named owners

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

`Worker.tick()` handled two distinct lifecycle stages in one large method:
revalidating and dispatching a newly queued plan, then recovering an existing
submission, observing provider state, persisting results, and finalizing
cleanup. Keeping both paths inline made the scheduler entry point difficult to
read and obscured their separate retry and recovery responsibilities.

## Decision

`Worker.tick()` remains responsible for claiming one job, resolving its
provider backend, preserving missing-backend behavior, and dispatching to one
of two stage functions:

- `worker_submission.submit_queued_job` validates a queued plan and begins
  provider submission.
- `worker_recovery.recover_claimed_job` reconciles or observes a claimed run,
  persists terminal evidence, and completes cleanup.

The stage modules receive the existing `Worker` object to preserve shared
store, settings, clock, backend, and lifecycle helpers. Their type-only import
of `Worker` does not add a runtime dependency cycle. SQL NULL and JSON-null
matching belongs to `store.py`, where the persistence representation is owned.

## Consequences

- The scheduler entry point shows the lifecycle branch without embedding both
  complete state machines.
- Submission and recovery remain separate, testable modules with explicit
  responsibilities.
- Existing Worker public methods and job-state semantics remain unchanged.
- The stage functions still use Worker lifecycle helpers; future work may
  introduce narrower collaborators if that reduces coupling without spreading
  state-machine complexity.
- The Gateway graph guard verifies acyclicity, and a focused AST guard ensures
  `tick()` delegates both stages.
