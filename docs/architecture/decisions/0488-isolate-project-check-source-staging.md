# ADR 0488: Isolate Project Checks source staging

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** immutable registered source validation and staging.

## Context

The Project Checks runner contained the logic that resolves the selected
workload, verifies repository ownership and visibility, binds an immutable
commit, validates registry paths and entrypoint, reads Contents API blobs,
checks Git blob IDs, and writes a fresh staging directory. This is a cohesive
source trust boundary and is distinct from event orchestration and container
execution.

## Decision

Move the complete source staging operation to `project_control.source` and
make the runner delegate. Preserve the existing `get` injection point for
offline tests. Migrate all tests to import the owner directly, delete the
runner definition, and guard unique ownership and delegation with an AST test.

## Consequences

- Immutable source identity, registry policy, filesystem staging, and blob
  integrity are maintained in one discoverable owner.
- Event and execution orchestration no longer embeds source trust logic.
- Existing path, size, visibility, identity, and no-overwrite checks remain
  unchanged.
