# ADR 0215: Route worker-facing RunPod lease operations through the coordinator

Status: accepted

## Context

`ProviderAccountLeaseStore` already owns durable lease persistence and its
atomic cross-table transactions. Worker completion and recovery paths still
called two of its finalization operations directly, bypassing the
`RunPodAccountLeaseCoordinator` used for reservation, transition, reconciliation,
and cleanup identity checks.

## Decision

Make the coordinator the only worker-facing caller of provider lease store
operations. It translates a run and lease context into the store's persistence
contract for cleanup-confirmed completion and pre-submission abort. The store
continues to own transactions, row locks, compare-and-set predicates, run-slot
release, and durable lease state.

An AST architecture test scans all Gateway runtime modules to prevent direct
worker-layer calls to provider lease store operations and verifies the
coordinator owns the required persistence calls.

## Consequences

- Worker completion and recovery code depend on the provider lifecycle
  coordinator instead of storage-shaped lease arguments.
- RunPod account lease semantics and atomicity remain in their existing owners.
- No schema, migration, provider call, or runtime configuration changes.
