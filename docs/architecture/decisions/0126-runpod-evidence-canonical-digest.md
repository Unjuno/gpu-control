# ADR 0126: use the core canonical digest for RunPod evidence

## Status

Accepted for A246.

## Context

Four RunPod evidence paths independently encoded normalized dictionaries as
sorted, compact JSON and hashed the UTF-8 bytes: account occupancy, Pod
inventory, current datacenter pricing, and catalog pricing. Their normalized
representations are persisted or compared as evidence fingerprints and use
the same canonical byte contract already owned by `gpu_control.canonical_json`.

## Decision

Use `sha256_digest` from the core canonical JSON module in all four paths.
Keep each evidence builder's field selection, sorting, normalization,
validation, and reference prefix local to its domain. Preserve the established
digest values with literal regression vectors and require these owners to call
the shared digest through an architecture test.

## Consequences

- Canonical JSON key ordering, separators, ASCII escaping, finite-number
  behavior, UTF-8 encoding, and SHA-256 conversion have one implementation.
- RunPod evidence semantics remain separate; only byte serialization and hash
  mechanics are centralized.
- The literal vectors prevent accidental fingerprint changes during later
  edits to the shared encoder.
