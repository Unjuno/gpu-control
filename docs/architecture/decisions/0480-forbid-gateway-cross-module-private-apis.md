# ADR 0480: Forbid Gateway cross-module private APIs

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** internal Gateway module boundaries.

## Context

Recent boundary fixes found private implementation details crossing module
ownership: Worker failure and normalization helpers, service persistence and
projection seams, Store SQL expressions, and provider-evidence encoding. These
dependencies were easy to introduce because existing tests guarded individual
operations, not the general module-local visibility rule.

## Decision

The Gateway architecture suite scans production Python modules and rejects
relative imports of underscore-prefixed names and calls to underscore-prefixed
attributes on objects other than `self`, `cls`, or `super()`. The one explicit
`_sites_provider_runtime` import is allowed because those imports intentionally
load the copied runtime boundary; it does not expose a callable private API.

## Consequences

- New cross-module dependencies must use an intentional public function or
  service method.
- Same-module implementation helpers remain private.
- Existing internal Python APIs and compatibility behavior are unchanged.
- The test should be narrowly extended when a new intentional private loader
  exception is established, with the reason recorded here.

The architecture test and full root suite pass locally. Exact-head PR CI remains
authoritative.
