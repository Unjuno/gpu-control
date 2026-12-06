# ADR 0476: Use the shared SQL/JSON-null expression

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** cross-database SQL expressions for unset JSON-backed columns.

## Context

`store.py` defined `_unset_json_value`, while `sql_expressions.py` defined
`is_sql_or_json_null`. Both emitted the same SQLAlchemy predicate for matching
SQL `NULL` and JSON `null` on SQLite and PostgreSQL. Submission imported the
private Store helper; recovery already used the shared SQL-expression owner.

## Decision

`sql_expressions.is_sql_or_json_null` is the only implementation. Submission
uses it for both handle-persistence compare-and-set updates, and the duplicate
Store helper and its SQLAlchemy imports are removed.

## Consequences

- Cross-database null semantics cannot drift between two identical helpers.
- Store no longer owns an unrelated expression utility.
- Submission and recovery depend on the shared SQL-expression owner.
- Architecture tests enforce the owner and all three call sites.
- No schema, query semantics, or persisted data changes.

Gateway and root Python suites pass locally; exact-head CI remains authoritative.
