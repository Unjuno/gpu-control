# ADR 0048: Give RunPod positive-decimal parsing one owner

**Status:** Accepted
**Date:** 2026-11-30

## Context

RunPod REST v1/v2 cost validation and two pricing catalog paths each parsed
`Decimal(str(value))`, translated conversion failures, and rejected non-finite
or non-positive values with identical messages. Each caller already depended
on the same `RunPodV2Error` type.

## Decision

Use `gpu_control.pricing.parse_positive_decimal()` for these four paths. It
owns conversion and positivity semantics, and accepts the caller's
`ValueError` subtype so provider error identity and field-specific messages
remain stable. Keep each provider field name and response contract at its
existing caller.

## Consequences

- RunPod cost and price values share one conversion and finite-positive rule.
- The core parser remains provider-independent and does not import RunPod
  modules.
- Architecture tests reject duplicate direct `Decimal(str(...))` parsers in
  RunPod modules.
- This does not unify catalog semantics, price freshness, or budget policy.
