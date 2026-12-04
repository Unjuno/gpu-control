# ADR 0248: split candidate-selection policy tests

## Status

Accepted for the isolated A228 refactoring batch.

## Context

`tests/test_selection.py` combined workload/candidate compatibility, approved
plan revalidation, cost ceilings, credit-backed quota, free-first selection,
and inventory failure behavior in one 577-line module. These rules change for
different reasons and are useful to run and review independently.

## Decision

Move compatibility and approved-plan revalidation cases to
`test_selection_compatibility.py`. Move cost, credit, quota, and free-first
routing cases to `test_selection_cost_policy.py`. Place the existing
requirements/evidence builders and fixed timestamps in `_selection_support.py`.
Keep test function names and ASTs unchanged. Do not alter selection behavior,
public schemas, or runtime modules in this batch.

## Consequences

- A contributor can find and run candidate compatibility or cost policy tests
  without scanning unrelated scenarios.
- Test setup remains explicit and shared through domain-specific builders,
  without introducing a generic fixture framework.
- Test behavior is preserved by exact AST equivalence.
- This test organization does not imply that provider-specific policy can be
  collapsed into one provider implementation.
