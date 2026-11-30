# ADR 0047: Share result payload shape and text validators

**Status:** Accepted
**Date:** 2026-11-30

## Context

`gpu_control.results` validated manifest/artifact keys and bounded text. The
provider finalization module independently implemented byte-identical checks
for captured provider result payloads, while already depending on the result
module for its error type, policy, manifest and artifact contracts.

## Decision

Keep these generic result-contract checks in `gpu_control.results` as
`require_exact_result_keys()` and `validate_result_text()`. Provider
finalization imports and uses them. Keep field names, maximum lengths, error
messages, provider-specific parsing, JSON byte budgets and timestamp semantics
at their existing domain boundaries.

## Consequences

- Manifest, artifact and provider-capture payloads share one exact-key and
  bounded-text implementation.
- Provider finalization no longer owns parallel generic validation logic.
- A package-boundary test prevents local copies from returning.
- This does not merge the separate lifecycle, execution-plan, capability or
  provider API validation contracts.
