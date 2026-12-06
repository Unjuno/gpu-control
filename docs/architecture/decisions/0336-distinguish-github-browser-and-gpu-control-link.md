# ADR 0336: Distinguish GitHub browser state from GPU Control linkage

- **Status:** accepted and implemented in source.
- **Date:** 2026-12-05
- **Scope:** owner-scoped GitHub connection MCP status, repository-listing
  responses, and ChatGPT setup guidance.

## Context

An owner can be authenticated in ChatGPT, signed into GitHub in a browser, and
have the GitHub App installed while GPU Control still has no persisted
owner-bound GitHub connection. The connection record is created only after
the one-time installation and linked-user authorization flow returns through
the GPU Control callback. The previous `github_repositories` summary said the
GitHub account was not connected, without stating which connection boundary it
meant. This encouraged agents and users to interpret a missing GPU Control
record as a missing browser login or App installation.

## Decision

- Define `github_connection_status.machine_state.connected` as the presence of
  the saved owner-bound GitHub App and linked-user authorization record.
- State explicitly in MCP tool descriptions and user-facing responses that
  this field does not report browser sign-in or GitHub-side installation state.
- When the saved record is absent, direct the owner to complete the
  `github_connection_start` one-time flow. Do not claim the user is logged out,
  and do not suggest restarting a still-usable authorization flow.
- Preserve current status codes, connection persistence, authorization gates,
  and repository/token scope.

## Consequences

The MCP reports the state it owns and avoids making claims about browser or
GitHub UI state it cannot observe. The owner can distinguish an already
signed-in browser/App installation from the missing callback completion.
Repository reads remain blocked until the owner-bound connection is persisted.

## Validation

The owner connection integration test asserts the disconnected response,
available next action, distinction in both tool descriptions, and repository
listing blocker. No live connection, credential, provider, budget, admission,
or deployment state is changed by this source change.
