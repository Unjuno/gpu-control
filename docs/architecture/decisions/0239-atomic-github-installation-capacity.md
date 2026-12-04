# ADR 0239: enforce GitHub installation capacity at OAuth completion

- **Status:** Accepted
- **Date:** 2026-12-03
- **Scope:** Sites Worker GitHub App owner-installation lifecycle

## Context

The setup link checked the current number of installations before creating a
one-time OAuth intent. That preflight did not reserve capacity. If an owner had
19 installations and completed two setup flows already in progress, both
callbacks could succeed and create 21 rows. `getOwnedGithubInstallations()`
then rejected the oversized set, making repository access unavailable until
manual repair.

## Decision

Include the owner's installation-capacity predicate in the atomic one-use
OAuth completion claim. A new installation is admitted only while the owner
has fewer than `MAX_GITHUB_INSTALLATIONS_PER_OWNER` records. Reconnecting an
installation already owned by that owner remains permitted when at the limit.
Keep the count and predicate SQL in `github_app_installation_store.js`, the
installation persistence owner. If a new installation cannot fit, return the
existing `GITHUB_INSTALLATION_LIMIT_REACHED` error and do not consume the OAuth
completion state or update linked identity/token records.

## Consequences

- The setup-time check remains a fast, friendly preflight; the completion claim
  is the concurrency-safe enforcement point.
- An owner's installation table cannot exceed the bound through overlapping
  callbacks, so bounded repository reads remain available.
- Selected/all repository coverage, exact-repository read-token scope, and the
  D1 schema are unchanged; no migration is required.

## Verification

`github_app_connection.test.js` creates 19 existing installations and two
pending OAuth completion states. The first callback reaches 20; the second is
rejected with the existing limit error and the row count remains 20. The test
failed against the previous implementation. Focused and full Sites test
results are recorded in the architecture progress ledger.
