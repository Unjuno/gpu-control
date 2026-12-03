# ADR 0136: Give Gateway provider-account lease persistence one owner

**Status:** Accepted in PR #82 source candidate  
**Date:** 2026-12-04

## Context

The general Gateway `Store` held RunPod-specific account lease validation,
reservation, challenge binding, run-bound transitions, recovery reads, and
terminal cleanup finalization. This mixed provider lifecycle authority into
general run storage and left the coordinator coupled to the broad Store.
Lease operations still need to share the Store transaction and row-lock policy
because allocation intent, run state, and active-slot accounting must change
atomically.

## Decision

`ProviderAccountLeaseStore` owns provider-account lease persistence and its
state transitions. `Store` composes it with the existing engine, transaction
factory, run/control tables, control-row lock, and finished-slot callback.
The RunPod coordinator receives only the lease repository. Worker cleanup and
recovery use the repository for atomic terminal finalization.

The `release_provider_account_lease` API remains removed under ADR 0131.
Provider-independent SQL/JSON-null matching is owned by
`sql_expressions.is_sql_or_json_null`, shared by lease persistence and worker
submission/recovery.

## Consequences

- Provider-specific lease rules have one dedicated persistence owner.
- Shared transaction boundaries and PostgreSQL/SQLite locking behavior remain
  unchanged; no schema or migration is added.
- A lease cannot be released independently of the run's terminal cleanup.
- The general Store still owns run persistence and shared transaction policy,
  not RunPod-specific lease lifecycle methods.

## Verification

Lease reservation, submission-intent binding, transition, cleanup,
pre-submission abort, recovery, database-runtime, and PostgreSQL coordination
contracts pass. The complete Gateway test suite passes with the CI `PYTHONPATH`;
PostgreSQL service-dependent tests are skipped when no service URL is configured.
Core and Gateway import graphs remain acyclic.
