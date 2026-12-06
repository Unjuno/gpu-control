# ADR 0353: Share PostgreSQL runtime-role test setup

**Status:** Accepted  
**Date:** 2026-12-05

## Context

The ACL matrix and effective-Store PostgreSQL suites each created a Store,
checked for a superuser test database, initialized the schema, and applied the
same runtime role scripts. Keeping those setup paths separate could let the
two suites test different role configurations unintentionally.

## Decision

Make `database_runtime_roles_test_support.py` the sole owner of disposable
PostgreSQL initialization and runtime-role grants. The ACL suite layers a
fixture over it that creates the unprivileged comparison role, seeds deliberate
over-grants, then reapplies the policy SQL to prove revocation. Both test
modules import their fixture rather than recreating database setup. Add an AST
guard against local `Store.initialize()` setup in those modules.

## Consequences

- The database lifecycle and baseline runtime-role policy have one test owner.
- The ACL reset regression still exercises preexisting over-grants.
- Service-dependent coverage remains in the existing disposable PostgreSQL CI
  job; no PostgreSQL semantics are claimed by local skipped tests.
- Production role SQL and runtime behavior are unchanged.
