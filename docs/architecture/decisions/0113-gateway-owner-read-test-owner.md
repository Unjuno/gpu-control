# ADR 0113: Separate Gateway owner-scoped read tests

**Status:** Accepted
**Date:** 2026-12-01

## Context

`test_experiment_api_lifecycle.py` covered prepare/submit policy, lifecycle
results, MCP dispatch, and owner-scoped reads. The read cases establish a
separate contract: status, result, list, cancel, cursors, and backend
observation projection must remain bound to the authenticated owner, and
status logs must be bounded.

The Gateway API contract workflow explicitly lists test modules. A test split
must preserve CI coverage.

## Decision

Move owner-isolation checks for status/result/list/cancel, pending result and
cancel scope, last-observation projection, bounded status logs, and owner-bound
list cursors into `test_experiment_api_owner_reads.py`. Keep preparation,
submission, result semantics, and protocol dispatch in the lifecycle module.
Add the new owner-read module to the same explicit Gateway API contract
invocation.

Test assertions and production code remain unchanged. The API and owner
contracts are unchanged.

## Consequences

- Owner-scoped read guarantees can be run and diagnosed independently from
  preparation and submission behavior.
- The test workflow's explicit list remains authoritative for contract-suite
  inclusion.
- No runtime behavior, persisted data, provider, credential, budget,
  admission, or deployment state changes.

## Validation

Focused lifecycle and owner-read tests pass (15); the full Gateway suite
passes. Exact-head CI for source commit
`3139cdad8c1bc962281d8bfa881dd31794e62769` passes: Gateway workflow run
`46485506336`, Project bridge run `46485506347`, and CI run `46485507092`.
