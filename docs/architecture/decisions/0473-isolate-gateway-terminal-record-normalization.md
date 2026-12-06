# ADR 0473: Isolate Gateway terminal record normalization

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** Python Gateway terminal provider result validation and bounding.

## Context

`Worker` owns job orchestration, durable terminal persistence, and coordination
with provider leases. It also contained pure terminal result validation,
identity binding, success-evidence checks, and size bounding. Recovery code
called this implementation through a private `Worker` method, coupling recovery
to an implementation detail and making the boundary less visible.

## Decision

`worker_terminal_record.normalize_terminal_record` is the sole owner of
terminal-state validation, schema-v2 result normalization and run binding,
success-evidence checks, and output-size bounding. It is a pure transformation:
it neither persists state nor performs provider cleanup. `Worker` retains
terminal persistence and lease lifecycle orchestration; recovery calls the
same normalization function directly.

## Consequences

- Result integrity rules have one explicit module owner.
- Worker orchestration no longer imports result schema validators.
- Recovery no longer depends on a private Worker method.
- Persistence and provider cleanup remain at their existing owners.
- The Gateway import graph gains one module and four direct import edges.

The architecture test enforces one definition and the expected call sites.
Focused architecture tests and the complete Gateway suite pass locally. Exact-
head CI remains the release validation authority.
