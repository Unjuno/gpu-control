# ADR 0053: Partition provider-account lease tests by lifecycle contract

**Status:** Accepted
**Date:** 2026-11-30

## Context

`test_provider_account_leases.py` combined lease reservation and schema
migration, atomic submission-intent/cancellation, worker-claim recovery, and
terminal cleanup. Its coverage was not invoked by Gateway CI, despite guarding
cross-run provider exclusivity and cleanup accounting.

## Decision

Retain the existing module name for lease ownership, transition, and migration
contracts. Move submission intent, recovery/fencing, and cleanup contracts into
separate modules. Keep the common persisted-run builder in one test-support
module and do not make test suites depend on each other. Run all four modules
in the dependency-installed Gateway API contract job.

## Consequences

- Changes are reviewable along the lease lifecycle's independent contracts.
- The same 17 test functions and their setup/assertion behavior are preserved.
- Previously unselected lease contracts become required Gateway CI coverage.
