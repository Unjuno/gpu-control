# ADR 0233: Split GitHub repository-access tests by contract

- **Status:** Accepted
- **Date:** 2026-12-03
- **Scope:** Sites Worker GitHub App test organization

## Context

`github_app_connection.test.js` covered App setup and callback lifecycle,
installation API behavior, linked-user identity, and repository authorization
in one large file. Repository authorization already has its own production
owner in `github_app_repository_access.js`, so locating its acceptance cases
required navigating unrelated connection tests.

## Decision

Move the owner-repository authorization, all-repository discovery, scoped
token, linked-user refresh, and multi-installation access cases into
`github_app_repository_access.integration.test.js`. Keep setup, OAuth,
installation API, and connection lifecycle cases in
`github_app_connection.test.js`. Share only the generated test key, fake
environment/tokens, migrated D1 database, HTTP response helper, and connection
seeder through `worker/test-support/github_app_test_support.js`.

## Consequences

Each test file now groups the contracts of its primary use case, and the shared
fixture has one owner. Assertions and test discovery remain unchanged. The
test support module is outside the Worker runtime root and is not packaged.
This does not change production code, OAuth semantics, authorization, schema,
or deployment.

## Verification

The prior and split test files pass all 19 GitHub setup/access cases together.
The full Sites suite, architecture graph, validation, and build are recorded
in the refactoring-progress ledger.
