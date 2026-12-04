# ADR 0047: Share result payload shape and text validators

**Status:** Accepted
**Date:** 2026-11-30

## Context

`gpu_control.results` validated manifest/artifact keys and bounded text. The
provider finalization module independently implemented byte-identical checks
for captured provider result payloads, while already depending on the result
module for its error type, policy, manifest and artifact contracts.

## Decision

Keep result-specific bounded text validation in `gpu_control.results` as
`validate_result_text()`. The duplicate exact-key checks were first consolidated
there, then generalized into `gpu_control.object_contracts.require_exact_keys()`
when execution plans and lifecycle payloads were found to have the same rule
(ADR 0049). Provider finalization imports the result text validator and the
generic exact-key validator. Keep field names, maximum lengths, error messages,
provider-specific parsing, JSON byte budgets and timestamp semantics at their
existing domain boundaries.

## Consequences

- Manifest, artifact and provider-capture payloads share one exact-key
  implementation and one result-text implementation.
- Provider finalization no longer owns parallel generic validation logic.
- A package-boundary test prevents local copies from returning.
- This does not merge the separate lifecycle, execution-plan, capability or
  provider API validation contracts.
