# ADR 0466: Split Gateway test-structure and fixture-ownership guards

- Status: accepted
- Date: 2026-12-06
- Decision owners: Gateway test maintainers

## Context

`test_test_module_contracts.py` combined distinct architecture concerns in one
457-line suite: Python test collection and CI manifest integrity, fixture
ownership across lifecycle/storage/provider tests, and source-loader reuse for
Gateway architecture checks. Contributors changing a single test boundary had
to navigate unrelated guard implementations in the same module.

## Decision

Move the test collection, duplicate-definition, CI-assignment, and architecture
test loader checks to `test_test_module_structure.py`. Move shared fixture
ownership checks to `test_test_fixture_ownership.py`. Keep the test logic and
assertions intact, assign both modules exactly once in the existing
`api-contracts.txt` manifest, and retain the manifest/duplicate-name guard.

## Consequences

- Test-structure policy and fixture policy have separate runnable owners.
- The existing CI job still runs all checks; no coverage or runtime contract is
  removed.
- Root architecture tests and Gateway manifest validation guard the new
  ownership split.
