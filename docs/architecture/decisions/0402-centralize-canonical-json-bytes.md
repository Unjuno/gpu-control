# ADR 0402: Centralize canonical JSON byte encoding

## Status

Accepted

## Context

The Python core owned canonical JSON text, but production callers independently
converted it to ASCII or UTF-8 bytes for fingerprints, signed evidence,
opaque cursors, and authorization persistence. A test-only adapter also
repeated this conversion. Because Python's canonical encoder uses
`ensure_ascii=True`, both ASCII and UTF-8 conversions currently produce the
same bytes, but the duplicated conversion sites could drift.

## Decision

`gpu_control.canonical_json.canonical_json_bytes` owns conversion of canonical
JSON text to ASCII bytes. `sha256_digest` and all Python runtime consumers that
need canonical JSON bytes use this helper. Domain-specific validation remains
at each boundary: signed authorization retains its flat-value and size limits,
receipts retain their scope and signature rules, and cursors retain their
shape and transport encoding.

Signed test fixtures import the production helper directly. The
`canonical_payload_test_support` adapter is removed, and AST architecture
guards enforce the shared production owner.

## Consequences

- Canonical JSON text and byte representation each have one Python authority.
- Existing serialized bytes, hashes, signatures, cursors, and persisted values
  remain unchanged; no data migration is required.
- Validation, signing domains, and client-facing cursor formats remain owned by
  their domain modules.
- Provider-specific or separately packaged runtimes may retain independent
  encoders where their deployment contract requires it; this decision applies
  to the shared Python core and Gateway.

Validation compares representative output bytes and runs core canonical JSON,
Gateway signing, receipt, cursor, persistence, and architecture-contract tests.
No provider jobs or live resources are used.
