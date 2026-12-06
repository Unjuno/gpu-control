# ADR 0482: Use the public dataclass reflection API

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** Gateway-to-core API boundary.

## Context

The Gateway credit-authorization verifier read
`CostBreakdown.__dataclass_fields__` directly. That is a private dataclass
implementation attribute and made the Gateway depend on core internals. The
Gateway architecture guard rejected private method calls but did not detect
non-call attribute reads.

## Decision

Use `dataclasses.fields(CostBreakdown)` to obtain the public field metadata.
Extend the Gateway AST guard to reject private attribute access through other
objects, while allowing same-class `self`, `cls`, and `super()` helpers.
Exercise both reads and calls with a synthetic source fixture.

## Consequences

- The credit-coverage comparison keeps the same set of field names.
- The private API rule now includes reads and method calls.
- Same-module helpers remain private, and runtime behavior is unchanged.
- This static check does not analyze arbitrary dynamic attribute access.
