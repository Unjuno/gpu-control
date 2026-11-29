# ADR 0019: Centralize R2 artifact storage capability

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-29
- **Scope:** Sites Worker R2 artifact binding readiness and object access.

## Context

`run_artifacts.js` already owned verified artifact object reads and writes,
while Colab lifecycle/readiness and Modal CPU readiness inspected the raw
`BUCKET` binding independently. The duplicate checks encoded capability
requirements at provider call sites and could drift from the storage boundary.

## Decision

1. `worker/run_artifacts.js` owns both raw R2 binding access and a narrow
   `runArtifactStorageAvailable` predicate for the operations a caller needs.
2. Colab readiness and submit require both `get` and `put`, because the flow
   retrieves and persists run artifacts. Modal CPU configuration requires
   `put`, because its readiness check only guarantees result persistence.
3. A static architecture check rejects raw `.BUCKET` references in every
   runtime module except `run_artifacts.js`.
4. Storage availability is distinct from provider readiness and does not
   create, test, or mutate a bucket. Provider lifecycle and artifact
   verification semantics remain with their existing owners.

## Consequences

- R2 binding method checks and object operations have one authority.
- Each caller still declares its actual read/write requirement explicitly.
- The architecture guard protects the boundary without imposing R2 access on
  unrelated modules.

## Revisit when

- Another runtime requires an R2 capability not expressible as read/write; or
- storage moves behind a provider-neutral artifact port with equivalent
  verified object semantics.
