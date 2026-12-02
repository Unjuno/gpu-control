# ADR 0231: Separate GitHub App configuration and installation reads

- **Status:** Accepted
- **Date:** 2026-12-03
- **Scope:** Sites Worker GitHub App configuration and installation records

## Context

After separating source authorization from GitHub connection lifecycle
(ADR 0230), `github_app_connection.js` still combined lifecycle operations
with composed environment readiness and a reusable owner-scoped installation
query. Repository source access and other callers needed those facts without
depending on the connection orchestration module.

## Decision

Give each stable responsibility one owner:

- `github_app_configuration.js` composes the individual App JWT, user OAuth,
  and token-vault configuration owners into readiness and OAuth client
  settings.
- `github_app_installation_store.js` owns the installation count bound and
  the owner-scoped D1 installation query.
- `github_app_connection.js` owns installation setup, OAuth lifecycle,
  connection status, persistence orchestration, and disconnect.
- `github_app_repository_access.js` owns linked-user token refresh and
  identity checks, live repository authorization, bounded discovery, and
  exact-repository source tokens.

Callers import configuration and installation reads from those direct owners.
Connection lifecycle does not depend on repository authorization, and source
authorization does not depend on connection orchestration.

## Consequences

The Worker gains two small modules, while connection orchestration loses
configuration composition and a generic store helper. Readiness, all-or-
selected installation semantics, exact-repository read-only token scope,
external contracts, database schema, and live grants do not change. The new
store is justified by shared query ownership and a single installation bound;
it must not grow into a generic persistence abstraction.

This source decision does not configure the production GitHub App or grant
access to private repositories. Deployment configuration and a user's App
installation remain separate prerequisites.

## Verification

The repository-owned architecture check enforces direct-owner imports and
prevents connection-to-source-access coupling. Sites tests, validation, and
build are recorded in the corresponding refactoring-progress entry.
