# ADR 0274: Keep RunPod lease finalization behind its coordinator

**Status:** Accepted in PR #82 source candidate  
**Date:** 2026-12-04

## Context

After provider-account lease persistence moved behind
`ProviderAccountLeaseStore`, the Worker and recovery function still assembled
RunPod lease identity fields and called its terminal finalization methods
directly. This left provider-specific lifecycle knowledge split between the
coordinator and its callers.

## Decision

`RunPodAccountLeaseCoordinator` owns the caller-facing operations for both
confirmed-cleanup finalization and a proven never-submitted abort. It maps the
current run and lease identities to the repository contract. The repository
continues to own all transactional writes and atomic run/lease/slot updates.
Worker and recovery code provide the observed terminal state, result, error,
record version, and time without rebuilding provider lease identity fields.

## Consequences

- RunPod lease lifecycle orchestration has one boundary.
- Database transaction and row-lock behavior remains in the persistence owner.
- Confirmed cleanup and never-started submission remain distinct operations.
- No provider API, schema, migration, or external interface changes.

## Verification

The complete Gateway test suite and Gateway architecture/import-graph guards
pass. A source ownership assertion prevents Worker and recovery from invoking
lease finalization directly.
