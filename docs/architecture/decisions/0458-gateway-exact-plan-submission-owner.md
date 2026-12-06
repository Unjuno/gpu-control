# ADR 0458: Give Gateway experiment submission its exact-plan gate owner

- Status: accepted
- Date: 2026-12-06
- Decision owners: Gateway experiment execution maintainers

## Context

`ExperimentService.submit` combined owner/scope checks, a locked persisted-run
read, approval and local-admission revalidation, provider evidence refresh,
provider capability checks, global inflight enforcement, and the atomic
queued-state/slot transition. The decision and reservation form one
execution-critical use case, but were embedded in the general service that
also owns preparation, approval, cancellation, observation, and list APIs.

## Decision

`experiment_submission.submit_experiment` owns the complete exact-plan
submission gate and queue reservation. `ExperimentService.submit` remains the
stable service entry point and delegates to the use case. The use case uses the
existing Store transaction and lock, revalidates the same current plan and
admission evidence, preserves provider feature gates, and atomically reserves
the existing inflight slot while transitioning the run to queued.

An architecture contract requires the service method to delegate and keeps the
submission checks and transaction in the submission owner. Existing service,
provider-evidence, local-policy, and PostgreSQL concurrency tests continue to
exercise the public service method.

## Consequences

- The submit decision and its atomic reservation are reviewed as one boundary.
- Existing service callers, approval semantics, provider policy, errors,
  concurrency guarantees, and run state transitions are unchanged.
- `service.py` is smaller by the submission gate implementation; no provider
  or execution policy was added.
