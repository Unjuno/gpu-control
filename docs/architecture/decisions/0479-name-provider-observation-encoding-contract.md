# ADR 0479: Name the provider-observation encoding contract

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** canonical bounded bytes used for signed provider observations.

## Context

`provider_observation_store` imported the private `provider_evidence._canonical`
helper to serialize verified observation envelopes for storage digests. The
encoding is part of the provider-evidence trust contract: it rejects invalid
finite JSON and enforces the evidence envelope bound. A private helper name
hid that intentional cross-module dependency.

## Decision

Rename `_canonical` to `canonical_observation_bytes` and use that single
function for signing, verification, envelope validation, and storage digest
calculation. The storage writer and reader import the named contract. Update
fixture and architecture checks to use and enforce that interface.

## Consequences

- Canonical observation bytes and the size bound remain owned by
  `provider_evidence`.
- Storage does not duplicate evidence serialization or depend on a private
  helper.
- Signature bytes and stored digests remain byte-for-byte unchanged.
- Candidate receipts and other domain canonical encoders retain their own
  domain error contracts.
- No database schema or persisted record changes.

Provider evidence, storage, and database runtime tests plus the complete
Gateway and root Python suites pass locally. Exact-head CI remains authoritative.
