# ADR 0352: Split effective-role PostgreSQL Store tests by behavior

**Status:** Accepted  
**Date:** 2026-12-05

## Context

`test_database_runtime_store_paths.py` had one PostgreSQL integration test
covering five independently failing behaviors: CPU terminal slot release,
RunPod cleanup, proven pre-submission abort, provider-observation row-lock
serialization, and paid-authorization reads under the worker role. Its local
database setup and nested run seeder were also hidden inside the test.

## Decision

Move disposable PostgreSQL role setup to one module-scoped fixture, promote the
existing run seeder to a test-local helper, and assign each behavior its own
test. Keep the current PostgreSQL CI manifest entry and preserve every
assertion and provider identity check.

## Consequences

- Failures identify the runtime Store contract that regressed.
- The tests continue to use the real disposable PostgreSQL service in CI;
  local runs without that service skip instead of claiming database coverage.
- No production schema, migration, role grant, provider behavior, or external
  contract changes.
