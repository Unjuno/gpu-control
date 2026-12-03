# ADR 0127: use the core digest for Modal billing evidence

## Status

Accepted for A247.

## Context

The read-only Modal billing observation validates and normalizes provider
values, then encoded its result as sorted compact JSON and computed SHA-256
locally. The core package already owns that canonical representation and
digest contract used by plans and other provider evidence.

## Decision

Keep billing response bounds, Decimal normalization, accepted fields,
quota-unavailable semantics, and the `fingerprint` field in
`modal_evidence.py`. Use `gpu_control.canonical_json.sha256_digest` for the
canonical fingerprint bytes and hash.

## Consequences

- Canonical encoding and digest rules have one implementation across the
  Modal observation and other Gateway evidence paths.
- The literal digest regression vector preserves existing billing evidence
  identity.
- The architecture guard prevents reintroducing local JSON/hash mechanics.
