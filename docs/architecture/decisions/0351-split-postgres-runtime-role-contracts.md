# ADR 0351: Split PostgreSQL runtime-role contract tests by behavior

**Status:** Accepted  
**Date:** 2026-12-05

## Context

`test_database_runtime_roles.py` had one test that combined a 62-entry ACL
matrix, role membership and ownership checks, token-bound slot release,
transaction rollback, protected-column writes, and secret-table reads. A
failure in any one area obscured which runtime-role contract had regressed.

## Decision

Keep PostgreSQL setup in one module-scoped fixture and keep the existing
dedicated PostgreSQL CI registration. Split the assertions into separate
tests for the privilege matrix, role and schema ownership, slot-release
idempotency, slot/count rollback, and protected mutations or secret reads.
Preserve the existing SQL checks and expected privilege values exactly.

## Consequences

- A failing database-role test identifies the affected boundary directly.
- The 62 privilege queries and expected values remain unchanged.
- Database-dependent behavior still requires the disposable PostgreSQL CI
  service; local collection without it reports skips rather than pretending to
  exercise PostgreSQL semantics.
- No production schema, role grants, migration, or runtime behavior changes.
