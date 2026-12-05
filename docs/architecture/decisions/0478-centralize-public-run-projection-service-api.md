# ADR 0478: Centralize public run projection behind the service API

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** safe public projection of persisted Gateway experiment runs.

## Context

`ExperimentService` already wrapped `project_public_run` to inject the current
settings and clock. Submission called that wrapper through the private
`_public_run` name, while the cursor-paginated list called
`project_public_run` directly and separately supplied those dependencies. That
left two caller contracts for the same security-sensitive projection.

## Decision

Expose `ExperimentService.public_run` as the single caller-facing service
operation. The service remains the only Gateway caller that supplies settings
and the clock to `project_public_run`. Submission and paginated listing use
`service.public_run` for each row.

## Consequences

- Candidate integrity and receipt verification remain in
  `run_public_view.project_public_run`.
- Settings and time injection have one Gateway boundary.
- List and submission use the same public view path.
- The private cross-module `_public_run` convention is removed.
- No result schema, public response, storage, or provider behavior changes.

Architecture guards require the service boundary, sole projection import,
and migrated callers. Complete Gateway and root Python suites pass locally;
exact-head CI remains authoritative.
