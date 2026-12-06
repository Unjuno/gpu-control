# ADR 0490: Isolate Project Checks container execution

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** trusted CPU container execution for Project Checks.

## Context

The runner directly owned environment scrubbing, container hardening arguments,
bounded subprocess output and lifetime, trusted build-context creation,
container execution, metric filtering, and cleanup. These rules form one
resource-isolation boundary distinct from request admission, source staging,
and receipt publication.

## Decision

Move the complete execution boundary to `project_control.execution`. Continue
using `gpu_control.container_runtime` as the canonical hardening policy and
the Project Checks JSON decoder for workload output. The orchestration runner
delegates to `execute`; tests import execution owners directly and assert that
the runner contains no duplicate definitions. Extend the environment inventory
to include the execution owner that constructs the scrubbed environment.

## Consequences

- Container creation, bounded process I/O, runtime evidence, and cleanup have
  one owner.
- Shared Docker hardening remains defined only in the reusable Python core.
- Project Checks workflow behavior and sanitized output contract are preserved.
