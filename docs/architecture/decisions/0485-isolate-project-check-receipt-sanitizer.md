# ADR 0485: Isolate the Project Checks receipt sanitizer

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** the separate GitHub Project Checks issue bridge.

## Context

Project Checks executes owner-selected source in a container, then a separate
trusted reporter consumes the resulting artifact. The artifact remains
untrusted even when it came from the expected workflow. `runner.py` previously
owned request orchestration, execution, and the public receipt schema and
sanitization rules.

## Decision

Move rejection primitives to `project_control.errors` and the strict
public-receipt reconstruction to `project_control.receipt`. Keep
`project_control.runner` responsible for orchestration and delegate to the
receipt owner. The sanitizer continues to bind the report to the request,
validate exact fields and bounded values, and reconstruct only the public
schema. Add an AST ownership test so the sanitizer has one definition and the
runner delegates to it.

## Consequences

- The trust-boundary validation has one discoverable owner and a focused test.
- Runner orchestration no longer embeds receipt validation policy.
- The reporter still treats execution artifacts as untrusted and exposes no
  additional fields.
- This is a GitHub Actions CPU-check bridge, separate from GPU provider
  execution and admission.
