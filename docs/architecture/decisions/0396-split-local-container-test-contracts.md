# ADR 0396: Separate local container policy tests from backend lifecycle tests

## Status

Accepted

## Context

`test_local_backend.py` mixed local-container construction and image provenance
policy with backend result parsing, dispatch refusal, registry state and
resource reconciliation. Contributors had to scan across both pure container
contracts and lifecycle behavior to run or update one area.

## Decision

Move container hardening, environment projection, immutable image and source
provenance checks into `test_local_container_contracts.py`. Keep backend
dispatch/result/reconciliation checks in `test_local_backend.py`. Assign both
modules exactly once to the existing Gateway API-contract CI suite.

## Consequences

- Container security policy and backend lifecycle have separately runnable
  test owners.
- Existing assertions are preserved; production code and runtime behavior do
  not change.
- The test-module assignment guard continues to catch missing or duplicate CI
  coverage.
