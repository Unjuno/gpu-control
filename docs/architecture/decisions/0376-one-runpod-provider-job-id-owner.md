# ADR 0376: Give RunPod provider job IDs one syntax owner

## Status

Accepted

## Context

The RunPod API client, Sites lifecycle recovery, terminal lease recovery, and
cleanup receipt code independently checked provider-managed job IDs against
the same ASCII URL-safe 4–128 character rule. Drift could make a job ID
accepted at one layer but unrecoverable or unverifiable at another.

## Decision

`worker/runpod_identity.js` owns the RunPod provider job ID predicate. The four
provider-facing consumers use it and retain their existing domain error
mapping. The provider account lease's 1–128 character field contract remains
separate because it is a broader persistence boundary, not the external
RunPod API identifier validator.

## Consequences

- Provider API, recovery, and cleanup use one job ID grammar.
- Boundary and architecture tests guard the current contract.
- No persisted schema, provider route, or public response shape changes.
