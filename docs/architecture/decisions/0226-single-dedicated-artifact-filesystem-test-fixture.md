# ADR 0226: Give the dedicated artifact-filesystem test fixture one owner

- **Status:** Accepted
- **Date:** 2026-12-03
- **Context:** Four Gateway test modules carried copies of the artifact
  root/device override; two isolated worker subprocess tests embedded the same
  stat wrapper in child source strings. Probe-directory setup was also copied
  between the artifact-store tests and the shared experiment-test support.
  These fixtures simulate one test condition and must stay consistent across
  parent and child processes.

## Decision

- Put probe-directory creation, the scoped stat wrapper, and the
  monkeypatch adapter in `gateway/tests/dedicated_filesystem_test_support.py`.
- Import those helpers directly from the new test-support owner; remove their
  former definitions from `experiment_api_test_support.py` and individual
  tests.
- Let isolated worker subprocess tests import the same support module through
  their explicit `gateway/tests` path rather than embed another copy.
- Guard unique ownership in `test_test_module_contracts.py` and run
  `test_artifact_storage.py` in Gateway CI.

## Consequences

- In-process, artifact-store, and child-process tests use one simulation
  implementation with the same scope: only the artifact root and probe
  directory report a distinct device.
- No production code or runtime dependency changes.
- Docker/PostgreSQL crash-recovery tests remain environment-gated; offline
  helper and artifact-storage contracts run in Gateway CI.
