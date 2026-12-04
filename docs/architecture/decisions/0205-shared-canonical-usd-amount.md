# ADR 0205: Share canonical USD amount parsing across authorizations

Status: accepted

## Context

Paid and credit authorization envelopes used the same canonical decimal-string
syntax and `Decimal` conversion in separate verifiers. Their business
constraints differ: paid authorization requires a positive amount, while
credit authorization permits zero.

## Decision

`gpu_gateway.canonical_usd_amount.parse_canonical_usd_amount` owns only the
shared nonnegative USD string syntax and conversion. Paid authorization keeps
its positive-only rule and error type; credit authorization keeps its zero
allowance, field mapping, and error type.

## Consequences

- Both boundaries parse money using one syntax and conversion implementation.
- Zero handling and authorization-specific errors remain local to each
  verifier.
- Existing accepted representations are preserved; no amount limits or
  persisted values change.
