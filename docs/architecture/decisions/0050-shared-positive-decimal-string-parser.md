# ADR 0050: Share positive decimal-string parsing for plans and receipts

**Status:** Accepted
**Date:** 2026-11-30

## Context

Approved execution plans and lifecycle submission receipts each parsed
serialized positive decimal strings with the same strict-string check,
`Decimal` conversion, finite-value rule and positivity rule. Their domain
exceptions differ.

## Decision

Use `gpu_control.pricing.parse_positive_decimal_string()` for both contracts,
passing the existing domain exception type. Keep provider response parsing in
`parse_positive_decimal()`: provider APIs may encode numeric amounts as JSON
numbers, while signed control-plane plans and receipts require strings.

## Consequences

- Plan and receipt decimal-string semantics cannot drift independently.
- Execution and lifecycle exception classes and field-specific messages remain
  stable.
- The parser stays independent of both consuming domains.
