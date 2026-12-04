# ADR 0227: Share artifact-device simulation across Gateway tests

- **Status:** Accepted
- **Date:** 2026-12-03
- **Context:** After centralizing artifact filesystem fixtures, capacity
  monitor, local-admission, and readiness tests still carried copies of the
  same test-only `Path.stat` device override. Some tests need to mark only the
  artifact root; readiness and worker tests need to mark both the root and its
  probe directory.

## Decision

- Keep `stat_with_distinct_artifact_device(paths, original_stat)` as the sole
  implementation of the test-only device override.
- Use that helper from all Gateway tests that simulate a distinct artifact
  filesystem, passing only the paths relevant to each test.
- Enforce unique ownership and reject duplicate `st_dev=2` implementations in
  `test_test_module_contracts.py`.

## Consequences

- The filesystem simulation behavior has one implementation while each test
  retains an explicit, minimal set of simulated paths.
- No production code or runtime behavior changes.
- Docker and PostgreSQL crash-recovery tests remain gated on their external
  test environments.
