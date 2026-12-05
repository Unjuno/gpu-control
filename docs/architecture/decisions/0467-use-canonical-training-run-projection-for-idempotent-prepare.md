# ADR 0467: Use the canonical training projection for idempotent prepare

- Status: accepted
- Date: 2026-12-06
- Decision owners: Sites training lifecycle maintainers

## Context

`training_list` and `training_status` projected persisted plan evidence through
`projectTrainingRun`, but an idempotent `training_prepare` replay reconstructed
state from only `cancelled_at` and `dispatch_claimed_at`. A completed run was
therefore returned as `dispatching`; its summary could also prompt for
admission or authorization even though the plan had already run.

## Decision

Have `training_prepare` load the same persisted lifecycle evidence and call
`projectTrainingRun`. Return the projected cleanup state and pending execution
state where applicable. Summarize existing, non-prepared runs as existing runs
that should be followed with `training_status`; describe succeeded and
cleanup-pending runs explicitly. Preserve the same owner/idempotency key,
plan fingerprint, and one-time dispatch behavior. Add the caller to the
projection ownership guard.

## Consequences

- Prepare replay, list, and status use one persisted run-state projection.
- A completed or unresolved run cannot be presented as a newly prepared run.
- The change performs no provider action and cannot create a second dispatch.
- Live provider terminal state and cleanup still require independent evidence;
  this source projection alone does not settle operational run records.
