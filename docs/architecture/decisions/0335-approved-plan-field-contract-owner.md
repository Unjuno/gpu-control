# ADR 0335: Keep approved-plan field type groups in one owner

- **Status:** accepted and implemented in source.
- **Date:** 2026-12-04
- **Scope:** Python `ApprovedExecutionPlan` validation and JSON restoration.

## Context

`ApprovedExecutionPlan` validates in-memory instances and restores serialized
plans. Both paths must classify the same integer, Decimal, and boolean fields.
The field names had been repeated in `validate_shape` and `from_dict`, so a new
field could be validated on one path and silently omitted from the other.

## Decision

- Define each typed field group once beside the approved-plan wire-key set.
- Use those groups in both shape validation and JSON restoration.
- Guard that the groups are unique, disjoint, and match the dataclass's typed
  fields and wire keys.
- Keep schema-version validation on its dedicated exact-version contract.

## Consequences

The plan builder, persisted JSON reader, and in-memory validation continue to
share one immutable plan schema. Adding or changing a typed plan field now
requires the type group and dataclass annotation to agree before tests pass.
Serialized keys and public error behavior are unchanged.

## Validation

Focused execution-plan, persistence, pricing, and provider architecture tests,
the full root Python suite, and `git diff --check` pass. An independent
read-only security review found no actionable issue in the field-group change.
No provider execution, credential, budget, or deployment state changed.
