# ADR 0021: Verify lowercase-hex parity with shared cross-runtime vectors

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** fixed-width lowercase-hex acceptance across the Sites Worker and
  Python control plane.

## Context

The Worker and Python control plane need separate language-native helpers for
hex validation and schema patterns. Those helpers can drift at important
boundaries such as exact length, uppercase input, non-hex characters, or
trailing line terminators. Existing tests in each language used separate
examples, so identical examples did not prove shared acceptance behavior.

## Decision

1. `sites/gpu-control-sites/contracts/lowercase-hex-vectors.json` is the shared
   conformance corpus for fixed-width lowercase-hex examples.
2. Python core tests, Gateway `ResultV2` contract tests, and Sites Worker tests
   consume the same valid and invalid strings. Worker tests exercise both the
   runtime validator and the patterns from production MCP tool schemas.
   Gateway tests validate the vectors against the production Pydantic result
   model; Python core tests separately check the shared helper's pattern.
3. Language-native helper implementations remain separate because each runtime
   has distinct byte-length, composition, schema, and packaging interfaces.
   The shared corpus is conformance evidence, not generated source code.
4. Range patterns and prefixed/composite contracts remain covered by the
   language-local tests that exercise those specific consumers.

## Consequences

- Critical fixed-width acceptance boundaries cannot drift silently between
  Python and Worker without a shared vector failing.
- Runtime-specific composition remains local and testable without creating a
  generator or introducing a cross-runtime runtime dependency.

## Revisit when

- A new fixed-width domain is added to either runtime; extend the shared corpus
  and both conformance tests; or
- One runtime changes its accepted alphabet or width semantics, requiring an
  explicit versioned contract rather than silently altering these vectors.
