# ADR 0145: Give prepared-run persistence one owner

**Status:** Accepted in PR #82 source candidate  
**Date:** 2026-12-04

## Context

The generic, candidate-bound GPU, and local-policy prepare paths each repeated
the same owner-scoped idempotency lookup, control-row lock, unfinished-run
limit, and run insertion transaction. Their validation and authorization
policies differ, but this shared persistence contract must remain consistent.

## Decision

Keep workload/provider-specific validation and plan construction in each
prepare path. Centralize the prepared-row transaction in
`ExperimentService._persist_prepared_run`, which owns the control lock,
owner/idempotency conflict check, unfinished-run limit, and insertion. The
caller supplies the already validated fingerprint, plan, initial state, and
optional local-admission fields.

## Consequences

- All three preparation paths share one atomic persistence policy.
- Provider selection and authorization distinctions remain explicit at their
  existing call sites.
- Existing idempotency, concurrency, local admission, and PostgreSQL behavior
  remain covered by the service and lifecycle suites.
- An AST contract prevents the three preparation paths from owning separate
  run-creation transactions.
