# ADR 0016: Order canonical JSON object keys by Unicode code point

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** canonical JSON object-key ordering in the Sites Worker, Modal adapter,
  and Python control package.

## Context

The Sites Worker and Modal adapter exchange signed canonical JSON bytes. Their
runtime-local encoders previously used their language's default key sort:
JavaScript compares UTF-16 code units, while Python compares Unicode code
points. ASCII-only keys concealed the difference. A supplementary-plane key
such as U+10000 sorts before U+E000 in JavaScript's default order but after it
in Python, producing different signed bytes for the same JSON object.

The Worker and Modal encoders already share exact UTF-8 byte vectors. The root
Python `gpu_control` package also sorts keys by code point, but intentionally
ASCII-escapes non-ASCII values for its persisted fingerprint format. That
distinct escaping behavior is retained; the package does not become a second
producer for the Worker-to-Modal signed-byte contract.

## Decision

1. Canonical JSON object keys are ordered by Unicode code point at every
   nesting level. Runtime implementations may remain local to their runtime.
2. Worker-to-Modal persisted and signed bytes are defined by the shared
   `sites/gpu-control-sites/contracts/canonical-json-vectors.json` corpus and
   must match byte-for-byte.
3. Python core fingerprint escaping remains unchanged for compatibility. Its
   object-key order is checked against the shared corpus wherever a vector
   declares `canonical_keys`.
4. Extend the shared vector corpus whenever a concrete cross-runtime contract
   needs another serialization edge case; do not centralize these separate
   runtime implementations behind a transport abstraction.

## Consequences

- Worker and Modal now produce the same key order for supplementary Unicode
  property names without changing ASCII-key ordering or signed field names.
- Existing Python fingerprint bytes and stored hashes remain unchanged.
- The vectors distinguish shared ordering semantics from runtime-specific
  escaping, avoiding a false claim that all Python and JavaScript encoders have
  identical bytes.

## Revisit when

- A persisted cross-runtime contract needs a different canonical JSON rule; or
- Python core and Sites begin exchanging fingerprints or signed payload bytes.
