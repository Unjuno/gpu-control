# ADR 0130: Give Gateway provider observations a dedicated repository

**Status:** Accepted in PR #82 source candidate  
**Date:** 2026-12-03

## Context

`gateway/gpu_gateway/store.py` combined run state, paid authorization, account
leases, heartbeat, and the separate provider capability-observation record.
Observation persistence has its own signed envelope, monotonic version rule,
integrity digest, freshness verification, and PostgreSQL row-lock contract.
Keeping this table-specific behavior inside the general Store made the
provider-evidence boundary harder to locate and change independently.

## Decision

`ProviderObservationStore` owns SQL persistence and integrity/freshness reads
for provider observations. The general `Store` composes it as
`store.provider_observations` and supplies its transaction policy. Provider
selection, the evidence collector, submission revalidation, and tests use this
repository directly; the former observation methods are removed from `Store`.

The shared transaction provider preserves SQLite `BEGIN IMMEDIATE` behavior.
Exact-plan submission continues to pass its existing transaction connection
to the locking observation read, so evidence revalidation remains serialized
with the same run-state transaction. Database schema, table privileges,
signing policy, envelope bytes, and public Gateway responses do not change.

## Consequences

- Provider-observation SQL and verification have one discoverable owner.
- `Store` remains the authority for shared run/authorization/lease state and
  transaction policy without owning every table-specific repository operation.
- The repository is implementation detail of the local Gateway; it does not
  change the production Sites product path or imply deployment.

## Verification

Gateway tests cover signed and monotonic writes, digest/index integrity,
freshness, exact candidate revalidation, SQLite lock behavior, and PostgreSQL
runtime-role access. A source ownership test prevents observation CRUD methods
from returning to `Store`.
