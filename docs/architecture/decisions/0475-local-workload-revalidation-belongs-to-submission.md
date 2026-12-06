# ADR 0475: Keep local workload revalidation in submission

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** revalidate registered local workload policy before job start.

## Context

`worker_submission.submit_queued_job` invoked
`Worker._current_local_registry_status`, a private Worker helper that loaded the
current registry and compared it with the prepared plan. The check is needed
only at submission time and its dependencies were imported into Worker solely
to serve this call.

## Decision

Move `_current_local_registry_status` into `worker_submission.py` and call it
directly from `submit_queued_job`. The submission use case owns revalidating
the registered workload immediately before starting it. Worker remains the
claim, persistence, and tick orchestrator.

## Consequences

- The private cross-module Worker method is removed.
- Registry loading and workload identity checks sit beside their submission
  decision and failure handling.
- No new module or compatibility layer is introduced.
- An AST architecture test guards the owner and call site.
- Gateway import graph edges decrease; the source map records the measured
  graph for A710.

Existing local-admission worker tests verify registry-change and unavailable
registry behavior. The full Gateway and root Python suites pass locally;
exact-head CI remains authoritative.
