# ADR 0173: share persisted owner-training cleanup projection

## Status

Accepted

## Context

Owner-training status and list read the same two D1 lifecycle facts:
`dispatch_claimed_at` and `cleanup_confirmed_at`. Each independently projected
those timestamps into the public cleanup states `not_required`, `confirmed`,
or `unknown`. The list query currently includes only dispatched runs, but its
projection still encoded a separate partial version of the same rule.

## Decision

Use `persistedTrainingCleanupState` as the sole projection of durable
dispatch/cleanup timestamps into a public owner-training cleanup state. Keep
the projection separate from provider-reported cleanup state: provider
observations and D1 cleanup timestamps are distinct evidence sources.
Callers retain their own terminal-result and timestamp requirements.

## Consequences

- Status and list derive durable cleanup state identically.
- Prepared plans report `not_required`; dispatched plans remain `unknown` until
  the D1 cleanup timestamp is written.
- Provider-result validation and cleanup evidence are not conflated.
- A focused architecture test prevents local timestamp projections from
  drifting between the two read paths.
