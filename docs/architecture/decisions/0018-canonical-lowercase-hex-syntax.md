# ADR 0018: Centralize lowercase hexadecimal syntax

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** canonical lowercase hexadecimal encoding syntax and fixed byte
  length in the Sites Worker.

## Context

Worker validators and MCP JSON Schemas repeated the same lowercase hexadecimal
character class and fixed-width quantifiers. The strings represented different
concepts—run IDs, commit SHAs, fingerprints, nonces, digests, cursors, and
artifact references—but shared one lexical representation. Duplicated syntax
could drift between runtime validation and the public tool schema.

## Decision

1. `worker/hex.js` owns lowercase hexadecimal validation by byte length,
   unanchored fragments for byte or digit lengths, and anchored patterns for
   schemas.
2. Runtime contracts and JSON Schemas use these helpers for the lexical
   lowercase-hex rule.
3. Generated anchored patterns use an absolute end-of-input assertion, so a
   final LF/CRLF cannot make schema validation accept bytes rejected by runtime
   byte-length checks.
4. Domain modules continue to own semantic distinctions, exact identifier
   purpose, prefixes, separators, and compound-format structure. Shared lexical
   syntax does not make one identifier interchangeable with another.
5. The architecture check rejects copied lowercase-hex character classes
   outside `hex.js`. Tests may still assert concrete patterns as fixtures.
6. `encodeHex` remains the canonical byte-to-hex encoder; the new validators
   and pattern helpers do not replace SHA or random-byte generation owners.

## Consequences

- Runtime validation and MCP schemas derive the same exact lowercase-hex shape
  from one source.
- Domain-specific errors and trust boundaries remain with their callers.
- Composite regexes still show their non-hex structure locally, while using a
  shared fragment for the embedded hexadecimal portion.

## Revisit when

- A protocol requires uppercase hex, variable-width hex, or a different
  canonical representation; or
- the schema contract can be generated from a typed domain format without
  exposing regex composition as the maintained interface.
