# ADR 0128: make run-intent and provider-lease agreement one contract

- **Status:** Implemented in PR #72 candidate
- **Date:** 2026-12-01
- **Decision owners:** Gateway maintainers

## Context

Several `ProviderAccountLeaseStore` operations independently compared the same
persisted fields across a run's submission intent, its current attempt, and a
provider-account lease. The comparisons covered provider, account scope, run,
owner, plan fingerprints, authorization ID, challenge digest, and sometimes
phase, lease state, and lease token. The repeated predicates were easy to let
drift as recovery or cancellation semantics changed.

The transaction owner must retain SQL lock order and operation-specific state
checks. The common identity agreement itself is pure and can be reviewed and
tested independently.

## Decision

Use `gpu_gateway.provider_account_lease_binding.submission_intent_matches_lease`
as the single verifier for the shared persisted binding. Supply an explicit
`ProviderLeaseIdentity`, allowed intent phases and allowed lease states; supply
the expected provider lease token when the operation is fenced by it. The
verifier also recomputes the canonical challenge binding through the authority
in ADR 0127. Keep transaction boundaries, lock ordering, cleanup receipt
checks, provider resource identity, run accounting, and cancellation rules in
their existing operation owners.

## Consequences

- Lease read, transition, cleanup completion, and pre-submission abort use the
  same identity and challenge-integrity rules.
- A field-drift regression test protects the contract across intent, lease,
  attempt, phase, state, digest, and lease-token mismatches.
- This is a source refactor only; it changes no persistence schema or provider
  execution behavior.
- The SQL store remains a cohesive lifecycle owner; the extraction does not
  split transactions by method or introduce a generic repository framework.

## Evidence

Focused lease and submission-intent tests pass (12). The full Gateway suite
passes (606 passed, 26 skipped), package-boundary and acyclic-import checks
pass (29), and compileall plus `git diff --check` pass at the local candidate.
