# ADR 0493: Guard the Project Checks runtime module graph

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** static module dependencies for the GitHub Project Checks tool.

## Context

Project Checks had been decomposed into cohesive runtime modules, but the
repository's dependency graph tests covered the reusable Python core, Gateway,
and Modal provider runtime without measuring this standalone tool. The recent
ownership checks prevented duplicate function definitions but would not detect
a new runtime import cycle or a dependency from `gpu_control` back into the
tool.

## Decision

Build the Project Checks runtime graph with the shared Python AST graph helper,
excluding its tests from the runtime module count. Fail CI on import cycles.
Keep `gpu_control` independent from `project_control`, and prevent Project
Checks modules at any package depth from importing Gateway, Sites Worker, or
provider-runtime implementations. Enforce module-local private APIs within
Project Checks. Record the runtime module/edge count in the architecture map
and assert it against source.

## Consequences

- Future modules and dependency edges are visible in the same source-of-truth
  map as the other guarded runtime graphs.
- Tests do not inflate runtime architecture measurements.
- The intended dependency direction remains tool-to-shared-core; shared core
  and host applications do not depend back on the tool.
- Recursive checks cover future runtime subpackages and private names/attribute
  reads across Project Checks module boundaries.
- Dynamic behavior is outside this static import guard and remains subject to
  runtime contract tests.
