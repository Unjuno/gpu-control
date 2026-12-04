# ADR 0111: Give Gateway provider-observation persistence one owner

- **Status:** implemented
- **Date:** 2026-12-01
- **Scope:** Python Gateway persistence of signed provider capability snapshots

## Context

`Store` owns durable run state, paid authorizations, provider-account leases,
and shared control state. It also contained the provider-observation write path
(signature verification, monotonic upsert and digest creation), read path
(row locking, digest and index-field checks), and verified-read path. The
provider evidence collector and provider selector therefore depended on a
general-purpose persistence object for a separate bounded data lifecycle.

## Decision

1. `ProviderObservationStore` in `provider_observation_store.py` owns all
   persistence, row-integrity checks, and signature verification for provider
   observations.
2. `Store` remains the durable database/transaction authority and composes
   `provider_observations`; the observation store reuses `Store.transaction`
   so SQLite writer serialization and PostgreSQL transaction behavior remain
   unchanged.
3. The collector and provider-selection code call the focused
   `read`/`write`/`read_verified` interface. The prior observation-specific
   methods are removed from `Store`; repository search found no other
   production or documented caller contract.
4. Migration definitions, signing policy, provider selection, and provider
   collection remain separate owners; this change only moves persistence and
   stored-row integrity checks.

## Consequences

- `Store` no longer mixes provider-observation persistence with run, lease,
  authorization, and heartbeat state.
- Storage tests can target the observation repository while normal lifecycle
  code uses the same shared transaction semantics.
- A static architecture test guards the single persistence owner.

## Evidence and limits

Gateway suite: 588 passed, 26 skipped. Python core/Gateway package-boundary
suite: 29 passed. Gateway's explicit import graph is acyclic at 49 modules and
139 edges. Exact-head PR checks pass: Gateway run `46482093858`, Project
bridge run `46482093893`, and CI run `46482094285`. These checks do not prove
hosted deployment or provider readiness; no provider, credential, budget,
admission, deployment, or experiment state changed.
