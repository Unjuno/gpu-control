# ADR 0367: Remove the unused provider challenge implementation

## Status

Accepted

## Context

`provider_account_challenge.py` contained a second implementation for validating,
canonicalizing, and hashing provider-created challenge payloads. No runtime
caller imported it. Active lease persistence and recovery use
`provider_challenge.bind_provider_challenge`, which owns the same bounded
payload checks and produces the normalized value and digest consumed by those
callers. A canonical-JSON architecture test still referenced the dead helper,
and ADR 0269 described that obsolete ownership.

## Decision

Keep `provider_challenge.bind_provider_challenge` as the sole challenge policy
and identity owner. Delete the unused implementation, remove its stale
canonical-serialization test entry, and mark ADR 0269 superseded. Do not add a
compatibility wrapper because repository-wide call-site inspection found no
runtime or test caller requiring it.

## Consequences

- Provider challenge policy has one executable implementation.
- Lease persistence and recovery continue to use the same payload and digest
  contract.
- The old ADR remains in history with an explicit superseding decision.
