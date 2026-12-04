# ADR 0270: Give paid-authorization persistence one owner

**Status:** Accepted in PR #82 source candidate  
**Date:** 2026-12-04

## Context

The Gateway `Store` combined general run coordination with the durable paid-
authorization envelope contract. That contract binds a verified envelope to
the exact owner, run, plan, live browser approval, expiry, and database integrity
digest. The reader also shares the run-row lock with approval changes and must
remain usable under the worker's read-only database role.

## Decision

`PaidAuthorizationStore` owns persistence and integrity-checked reads for paid
authorization envelopes. The Gateway `Store` composes it using the existing
transaction factory and `gateway_runs_v1` table. The verifier coordinator
receives the narrow storage port directly. The former persistence methods are
removed from `Store` after all internal callers and tests move to the new owner.

The shared transaction and run-row lock remain unchanged. The repository uses
the core canonical JSON encoder, retains the 16 KiB envelope bound, and keeps
all exact approval, owner, plan, validity, and digest checks at the storage
boundary. The schema, privileges, signed envelope, public API, and database
migration history do not change.

## Consequences

- Paid authorization persistence has one discoverable owner separate from
  generic run storage and signature/revocation verification.
- The coordinator cannot call arbitrary run-store operations through this
  dependency.
- Internal Python call sites use `Store.paid_authorization_store`; the former
  `Store.persist_verified_paid_authorization` and
  `Store.read_paid_authorization` methods are no longer available.
- PostgreSQL run-row serialization and worker SELECT-only privilege behavior
  remain part of the contract.

## Verification

Paid-authorization storage, coordinator, database-role, PostgreSQL lock-wait,
canonical-JSON ownership, and Gateway contract tests validate the change.
An architecture guard keeps canonical serialization in the core encoder and
paid-authorization envelope handling in this repository.
