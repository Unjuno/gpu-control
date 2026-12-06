# ADR 0495: Remove the inert Project Checks provider gate

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** provider isolation for the separate GitHub Project Checks workflow.

## Context

`project_control.ci_submission.demo_submission_only` described a provider
admission rule but had no runtime caller. Only its unit test imported it, so it
did not constrain the active Project Checks workflow. Keeping it implied a
security gate that did not exist.

## Decision

Delete the unused module and its self-contained test. Make the actual
architecture boundary authoritative: Project Checks runtime modules may use
the reusable CPU/container core but may not import `gpu_control.providers`,
Gateway, Sites Worker, or separately packaged provider runtimes. Extend the
shared AST import scanner to match hierarchical module prefixes across static
imports and literal dynamic loaders. Retain the existing exception and
private-API checks.

## Consequences

- There is no unused function mistaken for runtime provider admission.
- CI enforces provider isolation at the import boundary actually used by this
workflow.
- Dynamic module-name construction and other arbitrary Python data flow remain
outside this source guard; the workflow and container contract tests cover the
supported execution path.
