# ADR 0497: Split RunPod fixture ownership guards

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** root Python RunPod architecture and test-fixture contracts.

## Context

`tests/test_runpod_architecture.py` combined source-boundary checks for the
provider client and lifecycle with tests that inspect whether other test
modules reuse shared builders, response fakes, and result payloads. These
contracts have different subjects and change independently. The fixture-only
imports also obscured the smaller production-architecture suite.

## Decision

Keep the nine provider/source architecture checks in
`test_runpod_architecture.py`. Move the six fixture ownership checks to
`test_runpod_fixture_ownership_architecture.py` and keep the shared fixture
imports with those checks. Preserve test names and bodies; keep both suites in
normal root pytest discovery and list both in the repository-map reproduction
command.

## Consequences

- Provider architecture and fixture ownership can be run and changed
  independently.
- No shared scanner or generic test framework is introduced.
- The split changes test organization only; runtime behavior and coverage
  remain unchanged.
