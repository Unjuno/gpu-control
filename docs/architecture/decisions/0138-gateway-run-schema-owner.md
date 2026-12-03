# ADR 0138: Give Gateway run/control tables one schema owner

**Status:** Accepted in PR #82 source candidate  
**Date:** 2026-12-04

## Context

The SQLAlchemy definitions for the Gateway run ledger and control row lived in
`store.py`, alongside transaction policy and runtime persistence operations.
Many Gateway consumers imported those table objects through the Store module,
making the database schema look like an implementation detail of one adapter.

## Decision

`run_schema.py` owns the canonical SQLAlchemy `runs`, `control`, and shared
metadata objects. `Store.initialize()` continues to create that metadata after
applying migrations. Runtime and test callers import the tables from the schema
module. Migration logic remains in `migrations.py` and is not rewritten; its
historical table/column references describe upgrade behavior, not a second
declaration of current SQLAlchemy table objects.

## Consequences

- Run/control table definitions have one discoverable source.
- The Store module focuses on connection, transaction, and persistence behavior.
- Existing table names, columns, constraints, defaults, indexes, migrations,
  and initialization order remain unchanged.
- An AST guard rejects a second SQLAlchemy declaration of either table.

## Verification

The complete Gateway test suite and Gateway architecture/import-graph guards
pass. Runtime and test modules have no remaining imports of `runs` or `control`
from `store.py`; the current Gateway import graph remains acyclic.
