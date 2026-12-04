# ADR 0262: use the core encoder for provider challenge fingerprints

## Status

Accepted for A245.

## Context

`Store._canonical_provider_challenge` serialized untrusted provider challenge
data with sorted, compact, finite-number JSON before checking its byte limit,
scanning for secret-like field names, normalizing it through JSON, and hashing
the exact bytes. Other Gateway security-sensitive fingerprints already use
`gpu_control.canonical_json.canonical_json` for this representation.

## Decision

Use the core canonical JSON encoder before the existing Store-specific checks.
Keep the 16 KiB encoded-byte limit, depth-64 traversal, secret-key rejection,
JSON round-trip normalization, and SHA-256 of the encoded bytes. A literal
digest vector protects byte compatibility; the Store architecture contract
requires the shared encoder and rejects local `json.dumps` calls.

## Consequences

- Challenge persistence, normalization, and digesting retain their existing
  behavior while sharing the canonical JSON owner.
- Secret scanning and bounds remain local to the persistence security policy;
  the core encoder does not claim those responsibilities.
