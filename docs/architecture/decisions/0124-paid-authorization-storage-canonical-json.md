# ADR 0124: share canonical JSON encoding for paid-authorization storage

## Status

Accepted for A244.

## Context

The paid-authorization bridge signs and verifies an authorization envelope
using `signed_authorization.canonical_authorization_bytes`, which delegates
JSON formatting to `gpu_control.canonical_json.canonical_json`. The Store
repeated the same sorted, compact, ASCII-safe, finite-number JSON formatting
for the persisted envelope checksum in both its write and read paths.

## Decision

Use the core `canonical_json` encoder in both Store paths. Keep the Store's
16 KiB persistence bound and its domain-specific write/read failure behavior.
Continue hashing the encoded bytes with SHA-256 and comparing the read checksum
with `secrets.compare_digest`. A literal test vector protects the prior
persisted checksum, and an AST contract prevents the Store methods from
reintroducing local JSON encoders.

## Consequences

- Signature validation and durable paid-authorization checks use one JSON
  byte-format authority.
- The Store retains ownership of its persisted byte limit and checksum
  algorithm; database schema and authorization semantics are unchanged.
- Existing checksum values remain byte-compatible.
