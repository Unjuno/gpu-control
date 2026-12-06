# ADR 0499: Split Project Checks test owners

- **Status:** accepted in source; local suites and all four exact-head PR
  workflows pass; independent review is unavailable because scan startup
  rejected the worktree.
- **Date:** 2026-12-06
- **Scope:** Project Checks test organization only.

## Context

`project_control/tests/test_runner.py` combined 26 tests for command admission,
source staging, bounded container execution, workflow persistence, public
receipt validation, publishing, and static architecture boundaries in one
test class. This made it harder to locate the contract owner and run a focused
suite while several runtime modules already had separate ownership.

## Decision

Move the existing tests without changing their bodies into focused suites for
admission and source staging, execution and workflow, receipt and publication,
and architecture ownership. Share only the common test fixture through
`_test_support.py`; keep that helper in the test tree and leave production
interfaces and runtime behavior unchanged.

## Consequences

- Each test file now names the production responsibility it protects.
- All 26 existing test ASTs remain identical, and standard unittest discovery
  continues to find them.
- Shared fixture changes remain test-only and cannot become a runtime dependency.
- The split does not claim additional behavioral coverage or independent review.
