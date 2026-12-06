# ADR 0020: Centralize Python control-plane lowercase-hex syntax

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** lexical lowercase-hex patterns used by `gpu_control` and the
  Python Gateway.

## Context

The reusable Python core and Gateway repeated fixed-width and ranged
lowercase-hex patterns in runtime validators, Pydantic fields, authorization
records, artifact references, completion receipts, and compound identifiers.
These values have distinct domain meanings, but their shared lexical syntax
was maintained independently.

## Decision

1. `src/gpu_control/hex.py` owns the lowercase-hex character grammar and
   composable fixed-width or inclusive-range fragments and whole-value
   patterns.
2. The reusable core and Gateway import those patterns for validators and
   Pydantic schema fields. Prefixes such as `sha256:` and compound identifier
   structure are composed at the caller while reusing the common hex fragment.
3. A package-boundary test rejects literal lowercase-hex character classes
   outside `gpu_control.hex` in both Python runtime packages.
4. The public `validate_sha` input path remains case-insensitive and
   normalizes to lowercase. That user-input contract is intentionally distinct
   from canonical lowercase persisted IDs.
5. Separately packaged workload code does not import the core helper because it
   runs under a different package boundary and receives validated immutable
   inputs.

## Consequences

- Fixed-width, range, and SHA-256-prefixed lowercase-hex shapes have one
  Python control-plane owner.
- Runtime and Pydantic schema patterns share exact strings without merging
  identifier semantics or error ownership.
- Sites Worker remains a separate JavaScript runtime with its own equivalent
  lexical owner and contract tests.

## Revisit when

- A Python caller needs another exact width or range; add it through the
  common helper rather than copying the character grammar; or
- Workload packaging changes so standalone workload validation can safely
  depend on the reusable package.
