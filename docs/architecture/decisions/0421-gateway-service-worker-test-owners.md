# ADR 0421: separate Gateway service and Worker lifecycle test owners

**Status:** Accepted
**Date:** 2026-12-06

## Context

`gateway/tests/test_service.py` mixed direct `ExperimentService` contracts with
Worker execution, ambiguous-submit recovery, cancellation, and cleanup cases.
Those tests use the same `system` fixture and setup helpers, but exercise
different lifecycle owners. Keeping both responsibilities in one module made
it harder to run and change Worker recovery tests independently.

## Decision

Keep direct service API, ownership, approval, concurrency, and workload-limit
tests in `test_service.py`. Put Worker execution, restart, timeout/recovery,
lease fencing, cancellation, cleanup, and persisted-plan integrity cases in
`test_service_worker_lifecycle.py`. `service_test_support.py` owns the small
shared `prepare`, `queue`, and active-slot query helpers. Assign both test
modules to the existing Gateway API-contract CI manifest.

## Consequences

- Service and Worker lifecycle contracts can be discovered and run by their
  owning module while retaining the same shared database fixture.
- The persisted behavior, assertions, and external interfaces do not change.
- The CI module-assignment guard prevents either suite from being omitted or
  assigned more than once.
