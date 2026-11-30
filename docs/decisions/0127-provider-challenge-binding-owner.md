# ADR 0127: make provider challenge binding a domain contract

- **Status:** Implemented and verified in PR #72 candidate
- **Date:** 2026-12-01
- **Decision owners:** Gateway maintainers

## Context

`ProviderAccountLeaseStore` owns transactional allocation holds, submission
intent binding, lease transitions, cleanup reconciliation and release. It also
contained the pure validation and canonical digest logic for the
provider-adapter-supplied create challenge. That logic was called while
persisting, reading and transitioning leases, so the storage class mixed a
domain contract with SQL lifecycle ownership.

The challenge is untrusted adapter output. Before it can be persisted or used
to validate an intent, it must remain canonical JSON, bounded in encoded size
and nesting depth, free of secret-bearing keys, and bound to the same SHA-256
digest. These rules need one implementation shared by all lease operations.

## Decision

Move challenge validation and digest production to
`gpu_gateway.provider_challenge.bind_provider_challenge`. It returns an
explicit `ProviderChallengeBinding` with the normalized payload and digest, or
`None` when the input is invalid. Lease persistence and recovery use this
contract; the storage module no longer defines its own canonicalizer or digest
wrapper.

Preserve the current JSON serialization, size/depth limits, secret-key
patterns, hashing algorithm, stored JSON shape and fail-closed behavior. Do
not merge secret detection with unrelated authorization or provider schemas.

## Consequences

- Provider challenge policy has a single owner and a small explicit interface.
- The lease store is shorter and focuses on transactional persistence and
  lifecycle transitions.
- Existing persistence and recovery callers share the same validation result.
- New public provider protocols still require a separate versioned contract;
  this refactor does not make the legacy Gateway runtime current production.

## Evidence

The move is source-only and keeps the original canonical JSON and SHA-256
inputs. Existing lease and submission-intent tests exercise valid challenges,
secret-bearing keys, tuple-contained secrets, excessive nesting, and digest
binding through the production store path. Focused tests pass (11), the full
Gateway suite passes (605 passed, 26 skipped), and package-boundary/acyclic
import checks pass (29). The initial suite invocation without the CI
`PYTHONPATH` failed to collect two provider-runtime modules; the workflow's
declared paths fixed collection and the full suite passed.
