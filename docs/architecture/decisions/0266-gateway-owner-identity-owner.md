# ADR 0266: centralize Gateway owner identity derivation

## Status

Accepted for A249.

## Context

OIDC authentication and the offline issuer-migration command independently
derived the persisted owner identifier as SHA-256 of the issuer, a NUL
separator, and the subject. These values key owner-scoped runs, artifacts, and
authorization state, so the serialization must stay byte-identical.

## Decision

Use `gpu_gateway.owner_identity.owner_identity_digest` as the sole digest
implementation. Authentication passes the exact validated issuer and subject.
Migration retains its existing issuer trailing-slash normalization and
nonempty/NUL validation before calling the shared digest function.

## Consequences

- Authentication and migration use one stable owner-ID format.
- Boundary-specific validation and issuer normalization remain with their
  callers; the shared helper only owns the digest bytes.
- A fixed identity vector and architecture check protect persisted identity
  compatibility and prevent local copies.
