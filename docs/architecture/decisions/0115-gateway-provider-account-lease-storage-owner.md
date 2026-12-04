# ADR 0115: Give provider account lease persistence one owner

**Status:** Accepted
**Date:** 2026-12-01

## Context

Gateway `Store` mixed ordinary run persistence with provider account allocation
state. Its provider lease methods validated provider challenges, maintained
lease transitions, bound allocation leases to worker submission intents, and
atomically finalized runs after provider cleanup or a pre-submission abort.
`RunPodAccountLeaseCoordinator` already owned RunPod orchestration, but depended
on generic `Store` for this provider-specific persistence contract. The store
module had consequently grown to more than 900 lines and owned unrelated run,
provider-observation, paid-authorization, and account-lease persistence.

## Decision

Move the provider account lease record, transition policy, challenge validation,
reservation, worker-claim-bound reads and transitions, release, and atomic
cleanup/abort finalization into `ProviderAccountLeaseStore`. `Store` composes
this object with the existing engine, transaction factory, run table, control
row lock, and slot-release operation. This keeps the shared SQL transaction,
lock ordering, run intent fencing, and cleanup semantics intact without an
import from the lease store back to `Store`.

Inject the dedicated lease store into `RunPodAccountLeaseCoordinator` and
migrate Worker, recovery and repository test callers. Remove all prior
provider-lease methods and helpers from `Store`; retain no forwarding aliases.
The database schema, migration owner, worker-role privileges, provider API
calls, and persisted record formats remain unchanged.

## Consequences

- Provider account lease data and its lifecycle have one persistence owner.
- RunPod orchestration no longer depends on generic run storage.
- Cross-table atomic operations remain within the lease store because their
  correctness requires locking the provider lease, run, and control rows in a
  fixed order.
- `Store` remains the shared transaction and ordinary run-state owner; its
  current size is 233 lines. `ProviderAccountLeaseStore` is cohesive at 741
  lines because it owns the full persisted lease lifecycle.
- No database or external provider behavior changes.

## Validation

The focused provider lease, intent, recovery, cleanup, Gateway API cleanup,
PostgreSQL coordination, and package-boundary tests pass. The full Gateway test
suite passes with the CI provider-runtime `PYTHONPATH`. The AST dependency guard
reports an acyclic Gateway graph at 51 modules and 143 explicit runtime import
edges. `git diff --check` passes. Source commit `99629020` is pushed to PR #72;
exact-head checks pass: Gateway `46490159641`, Project bridge `46490159771`,
and CI `46490159836`.
