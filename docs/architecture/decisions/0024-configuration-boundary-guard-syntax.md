# ADR 0024: Guard configuration ownership across common access syntax

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** static Sites Worker configuration-ownership checks.

## Context

`check-worker-architecture.mjs` enforces single-owner environment bindings by
searching for direct `env.NAME` reads outside their owner module. A caller could
use bracket notation or destructure the binding and bypass that check while
still creating a second configuration interpretation.

## Decision

1. The boundary checker recognizes direct dot reads, optional-chain dot reads,
   string-literal bracket reads, and object destructuring directly from `env`.
2. The checker validates these detection patterns against representative
   syntax using the binding names under enforcement before scanning modules.
3. This static check is a lightweight source guard, not a general JavaScript
   data-flow analyzer. New access forms or aliases must be added explicitly;
   the project must adopt AST analysis only if its source patterns make this
   guard insufficient.

## Consequences

- Common syntax changes no longer silently bypass established configuration
  ownership rules.
- The guard remains dependency-free and easy to understand.
- Aliasing the environment object is outside the present check's proof scope.

## Revisit when

- New code legitimately reads protected settings through aliases; or
- architecture checks need data-flow guarantees beyond direct access forms.
