# ADR 0232: Centralize GitHub App installation capacity reads

- **Status:** Accepted
- **Date:** 2026-12-03
- **Scope:** Sites Worker GitHub App installation setup

## Context

ADR 0231 made `github_app_installation_store.js` the owner of the installation
limit and bounded owner-scoped record reads. The connection lifecycle still
issued its own installation `COUNT(*)` query before creating a setup intent.
That left the same table-read policy split across the store and orchestrator.

## Decision

Move the capacity check to `assertGithubInstallationCapacity()` in the
installation store. Connection setup calls this operation before inserting
the one-time setup intent. Extend the architecture guard so installation
capacity SQL cannot be reintroduced in the connection lifecycle. Test that an
owner at the limit receives the existing stable error and no setup intent is
created.

## Consequences

The D1 query and installation-count bound have one owner. Connection lifecycle
still owns state creation and OAuth transactions. The limit, error contract,
all-or-selected repository coverage, token scopes, database schema, and live
grants are unchanged. This preflight remains a usability bound; it is not a
database-atomic concurrency quota across simultaneous setup flows.

## Verification

The Worker architecture check enforces the SQL owner. The connection and
owner-selected source tests cover the stable limit behavior and unaffected
all-repository access contract. Full Sites tests and build are recorded in the
refactoring-progress ledger.
