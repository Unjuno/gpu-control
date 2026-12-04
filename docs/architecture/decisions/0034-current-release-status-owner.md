# ADR 0034: Keep current release state separate from architecture history

- **Status:** accepted and implemented in documentation via PR #72.
- **Date:** 2026-11-30
- **Scope:** repository documentation for changing release facts and
  architecture-batch evidence.

## Context

`docs/STATUS.md` had grown into a long list of exact test runs and architecture
refactoring details, while `docs/architecture/refactoring-progress.md` already
records each batch's finding, change, review and validation. The long opening
section mixed current PR/deployment facts with that historical detail, making
it harder to tell which observations were current and who owned each fact.

## Decision

- The opening section of `docs/STATUS.md` is the concise current release
  snapshot: current PR/source identity, latest source validation, review state,
  last observed live state with its date, and remaining release gates.
- Exact per-batch architecture findings, source commits, checks and reviews
  belong in `docs/architecture/refactoring-progress.md`.
- Dated deployment/provider snapshots may remain in `STATUS.md` for historical
  traceability, but must be explicitly labeled historical and never treated as
  current release evidence.
- The architecture index and backlog link to these authorities rather than
  repeating transient state.

## Consequences

- Readers can distinguish source, review, hosted configuration and live
  acceptance without scanning old CI lists.
- Architecture evidence keeps its detailed provenance in one ordered log.
- Historical records are retained; consolidation does not rewrite the facts
  that were true at their recorded times.

## Revisit when

- Release records move to a maintained external system with an equivalent
  dated audit trail; or
- architecture progress is moved into a versioned evidence store.
