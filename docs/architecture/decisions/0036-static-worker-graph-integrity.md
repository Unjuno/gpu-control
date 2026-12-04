# ADR 0036: Make static Worker graph discovery enforce integrity

- **Status:** accepted and implemented in source via PR #72.
- **Date:** 2026-11-30
- **Scope:** Sites Worker production modules and the shared module-discovery
  tooling used by architecture checks and packaging.

## Context

`discoverWorkerModules()` inventories production modules by parsing static ESM
imports and re-exports from the Worker directory. The architecture check had a
separate cycle traversal, but the build's shared discovery did not reject
cycles. In addition, dynamic ESM imports, CommonJS `require()`, and classic
`importScripts()` are not represented in the scanner's dependency graph. A
successful package discovery could therefore omit a dependency edge or allow a
cyclic module graph even though CI separately rejected the cycle.

## Decision

- `discoverWorkerModules()` is the authority for the production module graph.
- The graph is static ESM. Dynamic `import()`, `require()`, and
  `importScripts()` are rejected so the dependency inventory stays complete.
- Discovery rejects external and unresolved imports and cyclic dependencies.
- The architecture check and packager use the same discovery result; both
  retain the reachability assertion that rejects orphan runtime modules.
- Focused unit tests cover the graph rejection boundaries and valid import
  forms. This scanner is intentionally not a general JavaScript parser; new
  module-loading forms must be represented explicitly before use.

## Consequences

- The local build and CI architecture check agree on which Worker modules and
  dependency edges exist.
- Adding a new runtime loading mechanism requires updating the graph contract
  and its regression tests rather than silently bypassing discovery.
- The check remains intentionally limited to the repository's static Worker
  ESM conventions; it does not claim to parse arbitrary JavaScript syntax.

## Validation

`worker-module-graph.test.mjs` verifies static import/re-export discovery,
reachability, malformed declarations, cycles, dynamic imports, CommonJS and
classic-script loaders, unresolved local imports, and external imports. The
production architecture guard runs the same graph discovery used by the
packager. No provider calls or deployments are part of this decision.
