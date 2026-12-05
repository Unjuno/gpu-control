# ADR 0407: Split training lifecycle integration tests by state owner

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-05.

## Context

`training_tools.integration.test.js` combined owner-visible training state
projection with provider observation persistence, terminal reconciliation, and
result-cleanup behavior in one 467-line suite. The production boundaries
already assign persisted observation writes to
`training_provider_observations.js` and owner-visible list/status projection
to `training_plan_state.js`; `training_tools.js` composes them into the
provider-facing lifecycle.

## Decision

Split the integration cases into two suites:

- `training_lifecycle_projection.integration.test.js` owns cross-view list,
  exact-status, persisted-history, and recovery-action projection cases.
- `training_lifecycle_observations.integration.test.js` owns provider
  observation ordering, stale-response reconciliation, cleanup gating, and
  terminal-result persistence cases.

All 14 existing test bodies and assertions are preserved. The normal
`worker/*.test.js` command discovers both files; no separate test manifest or
fixture framework is added.

## Consequences

- Contributors can run the projection and provider-observation contracts
  independently while retaining integration coverage across the same D1 and
  tool boundaries.
- The test split follows existing state owners and does not create new runtime
  modules or interfaces.
- No provider lifecycle, database schema, public MCP contract, or production
  behavior changes.

## Validation

Run both focused suites, the full Sites tests, the Sites build, architecture
contracts, independent review, and exact-head PR CI. No provider, credential,
account, or deployed setting is accessed.
