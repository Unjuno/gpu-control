# ADR 0245: Give GitHub App repository permissions one policy owner

- **Status:** Accepted
- **Date:** 2026-12-03
- **Scope:** Sites Worker GitHub App installation and source-read contract

## Context

The same least-privilege repository permission set was repeated in installation
token requests, permission verification, the connection-start response, and
the MCP tool description. A change could widen one path while leaving another
at a different scope or reporting stale user guidance.

## Decision

`github_app_configuration.js` owns the immutable repository permission map and
its user-facing summary. Installation verification and both token-mint paths
use that map. Connection responses and the public MCP description derive from
the same owner. A repository-owned architecture test rejects inline copies in
runtime consumers and checks the setup instructions against the canonical
summary.

The value remains `contents: read` and `metadata: read`. Installation-wide
repository selection is still separate from each short-lived token's exact
repository scope.

## Consequences

There is one runtime source for the permissions requested and accepted by the
GitHub App. User guidance and tests can no longer silently describe a different
scope. This change does not modify installation coverage, tokens, secrets, or
production settings.

## Verification

GitHub App connection, MCP tool-contract, and setup-ownership tests pass, as do
the full Sites Worker and script suites. The Worker graph remains acyclic. No
GitHub API, provider, or production setting was changed.
