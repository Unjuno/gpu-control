# ADR 0139: Remove Store schema re-exports

**Status:** Accepted in PR #82 source candidate  
**Date:** 2026-12-04

## Context

After all Gateway consumers moved to `run_schema.py`, `store.py` still imported
the public names `runs`, `control`, and `metadata` for its own implementation.
Those imports unintentionally kept the old `store.*` paths available as module
attributes and could invite new code to bypass the schema owner.

## Decision

`store.py` imports these schema objects under private aliases and uses only those
aliases internally. The former module-level names are not preserved as
compatibility exports because repository callers have already migrated and no
external contract requires them.

## Consequences

- `run_schema.py` is the only supported import path for run/control schema
  objects.
- The Store implementation retains the same table objects and initialization
  behavior without advertising a second ownership surface.
- A source architecture guard protects the private aliases.

## Verification

The complete Gateway suite and Gateway architecture/import-graph guards pass.
No runtime or test module imports table objects from `store.py`.
