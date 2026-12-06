# ADR 0109: give GitHub user installation access one verifier

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

GitHub OAuth completion and later owner repository discovery independently
called the user's installation-repository endpoint and each parsed the full
paginated response. Both paths had to enforce the same provider total, page,
repository identity, duplicate, and completeness rules before binding or
returning repository access.

## Decision

Make `listUserAccessibleInstallationRepositories` the single owner of the
GitHub user-token installation-repository request and its bounded response
validation. Use it during initial installation binding and each subsequent
repository discovery. Keep App installation-token repository enumeration
separate; it is a different credential and authorization boundary. Enforce
the single user-token listing implementation in the Worker architecture guard.

## Consequences

- Both connection phases apply identical pagination, identity, and completeness
  checks.
- App installation-token enumeration retains its independent least-privilege
  contract.
- OAuth state binding, encrypted token storage, and owner selection semantics
  remain unchanged.
- Tests exercise the shared verifier at its bounds and failure cases.
- This is a source refactor only; it does not contact live GitHub or alter
  account credentials.
