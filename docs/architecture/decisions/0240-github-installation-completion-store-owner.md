# ADR 0240: Give GitHub installation completion one persistence owner

- **Status:** Accepted
- **Date:** 2026-12-03
- **Scope:** Sites Worker GitHub App owner-installation connection

## Context

The GitHub App connection orchestrator performed remote OAuth identity and
installation verification, sealed user tokens, then directly assembled a
three-statement D1 batch. The same module interpreted persisted conflict
states after the batch. This coupled network orchestration to the installation
tables and made the persistence operation's concurrency invariants harder to
review as one unit.

## Decision

`github_app_installation_store.js` owns the single
`persistGithubInstallationOAuthCompletion()` operation. It performs the
atomic one-use/capacity claim, gated owner-identity token upsert, installation
record upsert, and stable error classification for failed claims. The
connection orchestrator owns GitHub API verification, selected-repository
access resolution, token encryption, and supplies the verified values to this
store operation. The store does not perform network access, OAuth validation,
or cryptography.

The same store also owns disconnect persistence through
`disconnectGithubInstallation()`: it removes the owner's installation rows
and erases the encrypted user-token envelope. The connection module validates
the owner identity and retains the public result shape.

## Consequences

- The OAuth orchestrator no longer contains SQL for identity or installation
  records or disconnect cleanup and cannot partially reproduce those writes.
- The capacity bound, one-time completion nonce, and failure classification
  remain adjacent to the D1 writes that enforce them.
- External GitHub calls and token sealing remain outside the D1 persistence
  module; public error codes and the database schema do not change.

## Verification

The GitHub connection integration tests cover successful linking, replay,
owner/identity conflicts, capacity, and overlapping completion flows. The
capacity regression confirms a rejected second callback leaves its completion
state and linked identity untouched. See the A426 entry in
`docs/architecture/refactoring-progress.md`.
