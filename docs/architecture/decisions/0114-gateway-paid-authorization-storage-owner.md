# ADR 0114: Give paid authorization persistence a dedicated owner

**Status:** Accepted
**Date:** 2026-12-01

## Context

`Store` is the durable persistence boundary for Gateway run and provider-lease
state. It also contained paid-authorization envelope validation, canonical
serialization and digesting, exact approval binding, and verified readback.
That logic belongs to a separate security-sensitive concept and made the
general-purpose store responsible for policy tied to a particular authorization
protocol. `PaidAuthorizationCoordinator` consequently depended on the broad
`Store` surface for only two operations.

## Decision

Move the paid-authorization persistence contract to
`PaidAuthorizationStore.persist_verified` and `read_current`. Construct it
from `Store`'s existing transaction factory and run-table definition, without
importing `Store`, so the Gateway runtime graph remains acyclic. Inject this
narrow storage boundary into `PaidAuthorizationCoordinator` and migrate all
repository callers. Remove the old `Store` methods after confirming there are
no remaining callers.

Keep the existing run-row lock as the serialization point shared with approval
changes and worker reads. Preserve the table schema, envelope serialization,
digest, identity validation, clock checks, state/expiry rules, transaction
behavior and database role boundaries. No compatibility forwarding methods
are retained because the removed methods were internal and all repository
callers have migrated.

## Consequences

- Generic run/lease storage no longer implements paid-authorization policy.
- The coordinator can be tested against the two-operation storage contract
  without receiving the full run Store.
- Database schema and runtime privileges do not change.
- The shared run-row lock still protects approval state and worker read
  semantics across the component boundary.

## Validation

The paid-authorization storage, coordinator, signature, PostgreSQL-lock and
database-role focused tests pass. The full Gateway suite passes when run with
the provider-runtime `PYTHONPATH` used by CI. The repository package-boundary
suite passes and reports an acyclic Gateway graph at 50 modules and 141
explicit runtime import edges. Exact-head GitHub Actions pass for source
`5c2ebb10`: Gateway `46488324096`, Project bridge `46488324147`, and CI
`46488324437`.
